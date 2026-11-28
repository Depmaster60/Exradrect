"""Native WebRTC API blocking and address presentation masking."""
RTC='third_party/blink/renderer/modules/peerconnection/rtc_peer_connection.cc'
FACTORY='third_party/blink/renderer/modules/peerconnection/peer_connection_dependency_factory.cc'
ICE='third_party/blink/renderer/modules/peerconnection/rtc_ice_candidate.cc'
SDP='third_party/blink/renderer/modules/peerconnection/rtc_session_description.cc'
STATS='third_party/blink/renderer/modules/peerconnection/rtc_stats_report.cc'
PROMISE='third_party/blink/renderer/modules/peerconnection/rtc_session_description_request_promise_impl.cc'
CALLBACK='third_party/blink/renderer/modules/peerconnection/rtc_session_description_request_impl.cc'
TARGETS=(ICE,SDP,STATS,PROMISE,CALLBACK)
SWITCHES=('exradrect-webrtc-disabled','exradrect-webrtc-mask-ip')
HELPER=r'''
// Exradrect native persona v1: presentation masking never creates a UDP route.
namespace {
String ExradrectRtcMaskIp() {
  const auto ip = base::CommandLine::ForCurrentProcess()->GetSwitchValueASCII(
      "exradrect-webrtc-mask-ip");
  return ip.empty() ? String() : String::FromUtf8(ip);
}
[[maybe_unused]] String ExradrectRtcMaskText(const String& input) {
  const String ip = ExradrectRtcMaskIp();
  if (ip.empty()) return input;
  const auto bytes = input.Utf8();
  std::istringstream lines{std::string(bytes.data(), bytes.length())};
  std::string line, output;
  while (std::getline(lines, line)) {
    const bool cr = !line.empty() && line.back() == '\r';
    if (cr) line.pop_back();
    const bool candidate = line.starts_with("candidate:") || line.starts_with("a=candidate:");
    const bool connection = line.starts_with("c=IN ");
    const bool origin = line.starts_with("o=");
    if (candidate || connection || origin) {
      std::istringstream tokens(line);
      std::vector<std::string> parts;
      for (std::string part; tokens >> part;) parts.push_back(part);
      const std::string address(ip.Utf8().data());
      if (candidate && parts.size() >= 8) {
        parts[4] = address;
        for (size_t i = 6; i + 1 < parts.size(); ++i)
          if (parts[i] == "raddr") parts[i + 1] = address;
      } else if (connection && parts.size() >= 3) {
        parts[1] = address.find(':') == std::string::npos ? "IP4" : "IP6";
        parts[2] = address;
      } else if (origin && parts.size() >= 6) {
        parts[4] = address.find(':') == std::string::npos ? "IP4" : "IP6";
        parts[5] = address;
      }
      line.clear();
      for (const auto& part : parts) { if (!line.empty()) line += ' '; line += part; }
    }
    if (!output.empty()) output += '\n';
    output += line;
    if (cr) output += '\r';
  }
  if (!input.empty() && input[input.length()-1] == '\n') output += '\n';
  return String::FromUtf8(output);
}
}  // namespace
'''

def patch(relative,source,replace):
    if relative==RTC:
        error_anchor='''  MaybeDispatchEvent(RTCPeerConnectionIceErrorEvent::Create(
      address, port, host_candidate, url, error_code, error_text));'''
        source=replace(source,error_anchor,'''  // Exradrect native persona v1: ICE errors can contain interface addresses.
  if (base::CommandLine::ForCurrentProcess()->HasSwitch("exradrect-webrtc-mask-ip"))
    return;
'''+error_anchor)
        anchor='''RTCPeerConnection* RTCPeerConnection::Create(
    ExecutionContext* context,
    const RTCConfiguration* rtc_configuration,
    ExceptionState& exception_state) {
'''
        return replace(source,anchor,anchor+'''  // Exradrect native persona v1: applies to each Window/iframe constructor.
  if (base::CommandLine::ForCurrentProcess()->HasSwitch("exradrect-webrtc-disabled")) {
    exception_state.ThrowDOMException(DOMExceptionCode::kNotSupportedError,
                                     "WebRTC is disabled for this profile.");
    return nullptr;
  }
''')
    if relative==FACTORY:
        anchor='      VLOG(3) << "WebRTC routing preferences: "'
        return replace(source,anchor,'''      // Exradrect native persona v1: masked host candidates, no direct STUN UDP.
      if (base::CommandLine::ForCurrentProcess()->HasSwitch("exradrect-webrtc-mask-ip")) {
        port_config.enable_multiple_routes = false;
        port_config.enable_nonproxied_udp = false;
        port_config.enable_default_local_candidate = true;
      }
'''+anchor)
    source=replace(source,'namespace blink {','namespace blink {\n'+HELPER)
    source=replace(source,'namespace blink {','#include "base/command_line.h"\n#include <sstream>\n#include <vector>\n\nnamespace blink {')
    if relative==ICE:
        source=replace(source,'return platform_candidate_->Candidate();','return ExradrectRtcMaskText(platform_candidate_->Candidate());')
        for field in ('Address','RelatedAddress'):
            source=replace(source,'return platform_candidate_->'+field+'();','return ExradrectRtcMaskIp().empty() ? platform_candidate_->'+field+'() : ExradrectRtcMaskIp();')
        return source
    if relative==SDP:
        return replace(source,'return platform_session_description_->Sdp();','return ExradrectRtcMaskText(platform_session_description_->Sdp());')
    if relative in (PROMISE,CALLBACK):
        name='platform_session_description' if relative==PROMISE else 'description_platform'
        return replace(source,'description->setSdp('+name+'->Sdp());','description->setSdp(ExradrectRtcMaskText('+name+'->Sdp()));')
    if relative==STATS:
        # Candidate stats are the address-bearing part of the report.
        for key,setter in [('address','Address'),('related_address','RelatedAddress'),('ip','Ip')]:
            anchor='  SET_STAT(webrtc_stat.'+key+', v8_stat->set'+setter+');'
            source=replace(source,anchor,anchor+'\n  if (!ExradrectRtcMaskIp().empty()) v8_stat->set'+setter+'(ExradrectRtcMaskIp());')
        return source
    raise ValueError('Unexpected WebRTC mode target')
