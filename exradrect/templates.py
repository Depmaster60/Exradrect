"""Transactional settings-only templates, independent of browser session data."""
import json
import uuid
from .config_transfer import configuration_copy


class Templates:
    def __init__(self, store):
        self.store = store

    def save(self, name, config):
        if not name.strip() or len(name) > 120:
            raise ValueError('Название шаблона: от 1 до 120 символов.')
        cfg = configuration_copy(config)
        uid = str(uuid.uuid4())
        with self.store.db:
            self.store.db.execute('INSERT INTO templates VALUES(?,?,?)', (uid, name.strip(), json.dumps(cfg, ensure_ascii=False)))
        return uid

    def list(self):
        return [dict(r) for r in self.store.db.execute('SELECT * FROM templates ORDER BY name')]

    def delete(self, uid):
        with self.store.db:
            self.store.db.execute('DELETE FROM templates WHERE id=?', (uid,))

    def create(self, uid, prefix, count):
        if type(count) is not int or not 1 <= count <= 500:
            raise ValueError('Количество: от 1 до 500.')
        row = self.store.db.execute('SELECT config FROM templates WHERE id=?', (uid,)).fetchone()
        if row is None:
            raise ValueError('Шаблон не найден.')
        configs = []
        for i in range(count):
            cfg = configuration_copy(json.loads(row['config']))
            cfg['name'] = f'{prefix.strip()} {i+1:03}'
            configs.append(cfg)
        return self.store.create_many(configs)
