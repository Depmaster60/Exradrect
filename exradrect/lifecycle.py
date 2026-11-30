import json
import subprocess
import time
from pathlib import Path
from .model import browser_arguments, proxy_requires_relay
from .platform_win import inventory, matching_processes, close_windows


class Lifecycle:
    def __init__(self, store, browser, scanner=inventory):
        self.store, self.browser, self.scan = store, browser, scanner
        self.children = {}
        self.controllers = {}
        self.relays = {}
        self.udp_gateways = {}
        self.site_activity = None

    def reconcile(self):
        rows = self.scan()  # Fail closed if inventory is unavailable.
        for p in self.store.list() + self.store.list(True):
            if p['state'] == 'purging':
                continue
            live = matching_processes(rows, self.store.path(p['id']), json.loads(p['tracked']))
            if live:
                state = 'stopping' if p['state'] == 'stopping' else 'running'
                self.store.state(p['id'], state, live, False)
            elif p['state'] in ('running', 'starting', 'stopping', 'saving'):
                child = self.children.get(p['id'])
                code = child.poll() if child else None
                if child and code is None:
                    continue
                # Only a known, clean root exit can count as a confirmed local save.
                clean = code == 0
                if clean:
                    self.store.state(p['id'], 'saving')
                    self.store.db.execute('PRAGMA wal_checkpoint(FULL)')
                self.store.state(p['id'], 'stopped' if clean else 'recovery', [], clean)
                self.children.pop(p['id'], None)
                controller=self.controllers.pop(p['id'],None)
                if controller: controller.close()
                relay=self.relays.pop(p['id'],None)
                if relay: relay.close()
                gateway=self.udp_gateways.pop(p['id'],None)
                if gateway:gateway.close()
        return rows

    def idle(self, pid, recovery=False, *, purging=False):
        rows = self.reconcile()
        p = self.store.get(pid)
        if purging and p['state'] == 'purging':
            if matching_processes(rows, self.store.path(pid), json.loads(p['tracked'])):
                raise ValueError('Сначала закройте профиль.')
            return p
        if p['state'] != 'stopped' and not (recovery and p['state'] == 'recovery'):
            raise ValueError('Сначала закройте профиль или подтвердите восстановление.')
        return p

    def start(self, pid, *, geo_result=None, expected_config=None, extensions=False, open_url=None, browser_page=None):
        p = self.idle(pid)
        if expected_config is not None and p['config']!=expected_config:raise ValueError('Настройки изменились во время определения GeoIP. Повторите запуск.')
        if p['trashed']:
            raise ValueError('Сначала восстановите профиль из корзины.')
        if not Path(self.browser).is_file():
            raise ValueError('Выберите установленный chrome.exe или msedge.exe в настройках.')
        from .store import safe_tree
        directory = self.store.path(pid)
        safe_tree(directory, private=True)
        directory.mkdir(exist_ok=True)
        cfg=json.loads(p['config'])
        from .environment import prepare_languages, prepare_webrtc_policy
        relay=None; gateway=None; starting=False
        try:
            from .native_persona import require_native,required
            require_native(self.browser,cfg['environment'])
            from .proxy_geo import needs_timezone_lookup,profile_proxy,resolve_connection_geo,effective_environment
            if needs_timezone_lookup(cfg) and geo_result is None:
                geo_result=resolve_connection_geo(profile_proxy(self.store,pid,cfg['proxy']))
            cfg['environment']=effective_environment(cfg,geo_result)
            if cfg['environment'].get('webrtc')=='socks5_udp':
                if not cfg['proxy'] or cfg['proxy']['scheme']!='socks5':raise ValueError('WebRTC UDP требует SOCKS5 upstream с UDP ASSOCIATE.')
                from .socks_udp import WebRtcUdpGateway,SocksUdpAssociation,udp_error_text
                from .proxy_check import ProxyFailure
                if cfg['proxy']['auth']=='managed':
                    from .proxy_vault import load_proxy
                    upstream=load_proxy(self.store,pid,cfg['proxy'])
                else:
                    from .proxy_check import ProxyInput
                    upstream=ProxyInput('socks5',cfg['proxy']['host'],cfg['proxy']['port'])
                try:
                    association=SocksUdpAssociation(upstream,timeout=5)
                    association.close()
                except (OSError,ProxyFailure,ValueError) as error:
                    raise ValueError(udp_error_text(error)) from None
                gateway=WebRtcUdpGateway(upstream)
            if open_url:
                from .model import validate
                cfg['start_pages']=validate({'start_pages':[open_url]})['start_pages']
            monitor=self.site_activity
            dns=cfg.get('dns_server') or (monitor.default_dns if monitor else '')
            if (monitor is not None and monitor.active) or dns or cfg.get('blocked_domains'):
                from .proxy_relay import AuthProxyRelay
                relay=AuthProxyRelay(profile_proxy(self.store,pid,cfg['proxy']) if cfg['proxy'] else None,
                                     activity=monitor,profile=pid,blocked=cfg.get('blocked_domains',()),dns=dns)
            elif cfg['proxy'] and proxy_requires_relay(cfg['proxy']):
                from .proxy_relay import AuthProxyRelay
                relay=AuthProxyRelay(profile_proxy(self.store,pid,cfg['proxy']))
            args=browser_arguments(directory,cfg,relay.endpoint if relay else None,gateway.port if gateway else None)
            pages = cfg['start_pages']
            if extensions or browser_page:
                from .browser_pages import PAGES
                destination='chrome://extensions/' if extensions else PAGES[browser_page]
                args=args[:-len(pages)]+[destination]
                pages=[destination]
            prepare_languages(directory,cfg['environment'])
            prepare_webrtc_policy(directory,cfg['environment'])
            self.store.state(pid,'starting',[],False); starting=True
            if cfg['environment']:
                from .environment_runtime import launch_environment
                controller=launch_environment(self.browser,args[:-len(pages)],pages,cfg['environment'],transport='loopback')
                self.controllers[pid]=controller; child=controller.process
            else:
                child = subprocess.Popen([self.browser, *args], stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL, close_fds=True)
            self.children[pid] = child
            if relay: self.relays[pid]=relay
            if gateway:self.udp_gateways[pid]=gateway
            with self.store.db:
                self.store.db.execute('UPDATE profiles SET last_launch=? WHERE id=?', (time.time(),pid))
            self.store.event('launch_requested', pid)
        except Exception:
            if relay: relay.close()
            if gateway:gateway.close()
            self.udp_gateways.pop(pid,None)
            if starting: self.store.state(pid, 'recovery')
            raise

    def open_environment_check(self,pid):
        controller=self.controllers.get(pid)
        if controller is None or controller.process.poll() is not None:
            raise ValueError('Сначала запустите этот профиль с экспериментальным часовым поясом, CPU или экраном.')
        controller.open_url(controller.check_url())

    def measure_environment(self,pid):
        from .observations import measure
        controller=self.controllers.get(pid)
        if controller is None or controller.process.poll() is not None:raise ValueError('Запустите профиль с настроенным отпечатком.')
        return measure(self.store,pid,controller)

    def stop(self, pid):
        self.reconcile()
        p = self.store.get(pid)
        if p['state'] not in ('running', 'stopping'):
            raise ValueError('Профиль не работает.')
        self.store.state(pid, 'stopping')
        close_windows({r['ProcessId'] for r in json.loads(p['tracked'])})
        self.store.event('close_requested', pid)

    def recover(self, pid):
        self.idle(pid, recovery=True)
        self.store.state(pid, 'stopped', [], False)
        self.store.event('recovery_acknowledged', pid)

    def browser_identity(self):
        import hashlib
        with open(self.browser, 'rb') as f:
            return hashlib.file_digest(f, 'sha256').hexdigest()
