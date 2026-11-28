"""Native P2P UDP framing to a loopback SOCKS5 gateway and no-host ICE policy."""
UDP_HEADER='services/network/p2p/socket_udp.h'
UDP='services/network/p2p/socket_udp.cc'
NETWORK='content/browser/network_service_instance_impl.cc'
RTC='third_party/blink/renderer/modules/peerconnection/rtc_peer_connection.cc'
FACTORY='third_party/blink/renderer/modules/peerconnection/peer_connection_dependency_factory.cc'
TARGETS=(UDP_HEADER,UDP,NETWORK,RTC,FACTORY)
SWITCHES=('exradrect-webrtc-udp-port',)


def include_command(source,replace):
    if '#include "base/command_line.h"' not in source:
        anchor=next(line for line in source.splitlines() if line.startswith('#include "base/'))
        source=replace(source,anchor,'#include "base/command_line.h"\n'+anchor)
    return source


def patch(relative,source,replace):
    if relative==UDP_HEADER:
        return replace(source,'  std::unique_ptr<net::DatagramServerSocket> socket_;','''  // Exradrect native persona v1
  std::optional<net::IPEndPoint> exradrect_udp_gateway_;
  scoped_refptr<net::IOBuffer> exradrect_send_buffer_;
  std::unique_ptr<net::DatagramServerSocket> socket_;''')
    source=include_command(source,replace)
    if relative==UDP:
        source=replace(source,'#include <tuple>','#include <tuple>\n#include <vector>\n#include "base/strings/string_number_conversions.h"')
        source=replace(source,'  socket_ = socket_factory_.Run(net_log());\n\n  int result = -1;','''  // Exradrect native persona v1
  const auto* command = base::CommandLine::ForCurrentProcess();
  const bool gateway_mode = command->HasSwitch("exradrect-webrtc-udp-port");
  if (gateway_mode) {
    int port = 0;
    if (!base::StringToInt(command->GetSwitchValueASCII("exradrect-webrtc-udp-port"), &port) ||
        port < 1 || port > 65535 || !local_address.address().IsIPv4()) {
      OnError(); return;
    }
    exradrect_udp_gateway_ = net::IPEndPoint(net::IPAddress::IPv4Localhost(), port);
  }
  socket_ = socket_factory_.Run(net_log());

  int result = -1;''')
        source=replace(source,'  if (min_port == 0) {\n    result = socket_->Listen(local_address);','''  if (gateway_mode) {
    result = socket_->Listen(net::IPEndPoint(net::IPAddress::IPv4Localhost(), 0));
  } else if (min_port == 0) {
    result = socket_->Listen(local_address);''')
        source=replace(source,'    auto data = recv_buffer_->first(static_cast<size_t>(result));','''    auto data = recv_buffer_->first(static_cast<size_t>(result));
    // Exradrect native persona v1: reject every packet outside the gateway.
    if (exradrect_udp_gateway_) {
      if (recv_address_ != *exradrect_udp_gateway_ || data.size() < 10 ||
          data[0] || data[1] || data[2]) return true;
      const size_t address_size = data[3] == 1 ? 4 : data[3] == 4 ? 16 : 0;
      const size_t header_size = 4 + address_size + 2;
      if (!address_size || data.size() < header_size) return true;
      net::IPAddress original(data.subspan(size_t{4}, address_size));
      const uint16_t port = (static_cast<uint16_t>(data[header_size - 2]) << 8) |
                            data[header_size - 1];
      if (!port) return true;
      recv_address_ = net::IPEndPoint(original, port);
      data = data.subspan(header_size);
    }''')
        before='''  int result = socket_->SendTo(packet.data.get(), packet.size, packet.to,
                               base::BindOnce(callback_binding));'''
        after='''  // Exradrect native persona v1: the only UDP destination is loopback.
  net::IPEndPoint destination = packet.to;
  net::IOBuffer* send_data = packet.data.get();
  size_t send_size = packet.size;
  if (exradrect_udp_gateway_) {
    const auto& address = packet.to.address();
    if ((!address.IsIPv4() && !address.IsIPv6()) || packet.size > 65000) {
      OnError(); return false;
    }
    const auto bytes = address.bytes();
    std::vector<uint8_t> framed = {0, 0, 0, static_cast<uint8_t>(address.IsIPv4() ? 1 : 4)};
    framed.insert(framed.end(), bytes.begin(), bytes.end());
    framed.push_back(static_cast<uint8_t>(packet.to.port() >> 8));
    framed.push_back(static_cast<uint8_t>(packet.to.port() & 255));
    const auto content = packet.data->first(packet.size);
    framed.insert(framed.end(), content.begin(), content.end());
    exradrect_send_buffer_ = base::MakeRefCounted<net::IOBufferWithSize>(framed.size());
    exradrect_send_buffer_->span().first(framed.size()).copy_from(framed);
    send_data = exradrect_send_buffer_.get();
    send_size = framed.size();
    destination = *exradrect_udp_gateway_;
  }
  int result = socket_->SendTo(send_data, send_size, destination,
                               base::BindOnce(callback_binding));'''
        source=replace(source,before,after)
        return replace(source,'    result = socket_->SendTo(packet.data.get(), packet.size, packet.to,\n                             std::move(callback_binding));',
            '    result = socket_->SendTo(send_data, send_size, destination,\n                             std::move(callback_binding));')
    if relative==NETWORK:
        return replace(source,'          options.WithDisplayName(u"Network Service");','''          options.WithDisplayName(u"Network Service");
          // Exradrect native persona v1
          const auto* command = base::CommandLine::ForCurrentProcess();
          if (command->HasSwitch("exradrect-webrtc-udp-port")) {
            options.WithExtraCommandLineSwitchKeyValues({{
                "exradrect-webrtc-udp-port",
                command->GetSwitchValueASCII("exradrect-webrtc-udp-port")}});
          }''')
    if relative==RTC:
        source=replace(source,'  switch (configuration->bundlePolicy().AsEnum()) {','''  // Exradrect native persona v1: gather real server-reflexive candidates via SOCKS.
  if (base::CommandLine::ForCurrentProcess()->HasSwitch("exradrect-webrtc-udp-port") &&
      web_configuration.type == webrtc::PeerConnectionInterface::kAll) {
    web_configuration.type = webrtc::PeerConnectionInterface::kNoHost;
  }
  switch (configuration->bundlePolicy().AsEnum()) {''')
        return replace(source,'    case webrtc::PeerConnectionInterface::kAll:\n      result->setIceTransportPolicy(',
            '    case webrtc::PeerConnectionInterface::kNoHost:\n    case webrtc::PeerConnectionInterface::kAll:\n      result->setIceTransportPolicy(')
    if relative==FACTORY:
        return replace(source,'      VLOG(3) << "WebRTC routing preferences: "','''      // Exradrect native persona v1: P2P UDP is encapsulated by the network service.
      if (base::CommandLine::ForCurrentProcess()->HasSwitch("exradrect-webrtc-udp-port")) {
        port_config.enable_multiple_routes = false;
        port_config.enable_nonproxied_udp = true;
        port_config.enable_default_local_candidate = false;
      }
      VLOG(3) << "WebRTC routing preferences: "''')
    raise ValueError('Unexpected WebRTC target')
