/*
 * Copyright (C) 2012 Google Inc. All rights reserved.
 *
 * Redistribution and use in source and binary forms, with or without
 * modification, are permitted provided that the following conditions
 * are met:
 *
 * 1. Redistributions of source code must retain the above copyright
 *    notice, this list of conditions and the following disclaimer.
 * 2. Redistributions in binary form must reproduce the above copyright
 *    notice, this list of conditions and the following disclaimer
 *    in the documentation and/or other materials provided with the
 *    distribution.
 * 3. Neither the name of Google Inc. nor the names of its contributors
 *    may be used to endorse or promote products derived from this
 *    software without specific prior written permission.
 *
 * THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
 * "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
 * LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
 * A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
 * OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
 * SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
 * LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
 * DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
 * THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
 * (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
 * OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
 */

#include "third_party/blink/renderer/modules/peerconnection/rtc_ice_candidate.h"

#include <cstdint>
#include <optional>
#include <utility>

#include "third_party/blink/renderer/bindings/core/v8/script_value.h"
#include "third_party/blink/renderer/bindings/core/v8/v8_object_builder.h"
#include "third_party/blink/renderer/bindings/modules/v8/v8_rtc_ice_candidate_init.h"
#include "third_party/blink/renderer/bindings/modules/v8/v8_rtc_ice_candidate_type.h"
#include "third_party/blink/renderer/bindings/modules/v8/v8_rtc_ice_component.h"
#include "third_party/blink/renderer/bindings/modules/v8/v8_rtc_ice_protocol.h"
#include "third_party/blink/renderer/bindings/modules/v8/v8_rtc_ice_server_transport_protocol.h"
#include "third_party/blink/renderer/bindings/modules/v8/v8_rtc_ice_tcp_candidate_type.h"
#include "third_party/blink/renderer/core/execution_context/execution_context.h"
#include "third_party/blink/renderer/core/frame/web_feature.h"
#include "third_party/blink/renderer/platform/bindings/exception_state.h"
#include "third_party/blink/renderer/platform/heap/garbage_collected.h"
#include "third_party/blink/renderer/platform/instrumentation/use_counter.h"
#include "third_party/blink/renderer/platform/peerconnection/rtc_ice_candidate_platform.h"
#include "third_party/blink/renderer/platform/wtf/text/wtf_string.h"

#include "base/command_line.h"
#include <sstream>
#include <vector>

namespace blink {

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


RTCIceCandidate* RTCIceCandidate::Create(
    ExecutionContext* context,
    const RTCIceCandidateInit* candidate_init,
    ExceptionState& exception_state) {
  if (candidate_init->sdpMid().IsNull() &&
      !candidate_init->sdpMLineIndex().has_value()) {
    exception_state.ThrowTypeError("sdpMid and sdpMLineIndex are both null.");
    return nullptr;
  }

  String sdp_mid = candidate_init->sdpMid();

  std::optional<uint16_t> sdp_m_line_index = candidate_init->sdpMLineIndex();
  if (!sdp_m_line_index) {
    UseCounter::Count(context,
                      WebFeature::kRTCIceCandidateDefaultSdpMLineIndex);
  }

  return MakeGarbageCollected<RTCIceCandidate>(
      MakeGarbageCollected<RTCIceCandidatePlatform>(
          candidate_init->candidate(), sdp_mid, std::move(sdp_m_line_index),
          candidate_init->usernameFragment(),
          /*url can not be reconstruncted*/ String()));
}

RTCIceCandidate* RTCIceCandidate::Create(
    RTCIceCandidatePlatform* platform_candidate) {
  return MakeGarbageCollected<RTCIceCandidate>(platform_candidate);
}

RTCIceCandidate::RTCIceCandidate(RTCIceCandidatePlatform* platform_candidate)
    : platform_candidate_(platform_candidate) {}

String RTCIceCandidate::candidate() const {
  return ExradrectRtcMaskText(platform_candidate_->Candidate());
}

String RTCIceCandidate::sdpMid() const {
  return platform_candidate_->SdpMid();
}

std::optional<uint16_t> RTCIceCandidate::sdpMLineIndex() const {
  return platform_candidate_->SdpMLineIndex();
}

RTCIceCandidatePlatform* RTCIceCandidate::PlatformCandidate() const {
  return platform_candidate_.Get();
}

void RTCIceCandidate::Trace(Visitor* visitor) const {
  visitor->Trace(platform_candidate_);
  ScriptWrappable::Trace(visitor);
}

String RTCIceCandidate::foundation() const {
  return platform_candidate_->Foundation();
}

std::optional<V8RTCIceComponent> RTCIceCandidate::component() const {
  return V8RTCIceComponent::Create(platform_candidate_->Component());
}

std::optional<uint32_t> RTCIceCandidate::priority() const {
  return platform_candidate_->Priority();
}

String RTCIceCandidate::address() const {
  return ExradrectRtcMaskIp().empty() ? platform_candidate_->Address() : ExradrectRtcMaskIp();
}

std::optional<V8RTCIceProtocol> RTCIceCandidate::protocol() const {
  return V8RTCIceProtocol::Create(platform_candidate_->Protocol());
}

std::optional<uint16_t> RTCIceCandidate::port() const {
  return platform_candidate_->Port();
}

std::optional<V8RTCIceCandidateType> RTCIceCandidate::type() const {
  return V8RTCIceCandidateType::Create(platform_candidate_->Type());
}

std::optional<V8RTCIceTcpCandidateType> RTCIceCandidate::tcpType() const {
  String tcp_type = platform_candidate_->TcpType();
  if (tcp_type.IsNull()) {
    return std::nullopt;
  }
  return V8RTCIceTcpCandidateType::Create(tcp_type);
}

String RTCIceCandidate::relatedAddress() const {
  return ExradrectRtcMaskIp().empty() ? platform_candidate_->RelatedAddress() : ExradrectRtcMaskIp();
}

std::optional<uint16_t> RTCIceCandidate::relatedPort() const {
  return platform_candidate_->RelatedPort();
}

String RTCIceCandidate::usernameFragment() const {
  return platform_candidate_->UsernameFragment();
}

String RTCIceCandidate::url() const {
  return platform_candidate_->Url();
}

std::optional<V8RTCIceServerTransportProtocol> RTCIceCandidate::relayProtocol()
    const {
  String relay_protocol = platform_candidate_->RelayProtocol();
  if (relay_protocol.IsNull()) {
    return std::nullopt;
  }
  return V8RTCIceServerTransportProtocol::Create(relay_protocol);
}

ScriptObject RTCIceCandidate::toJSONForBinding(ScriptState* script_state) {
  V8ObjectBuilder result(script_state);
  result.AddString("candidate", platform_candidate_->Candidate());
  result.AddString("sdpMid", platform_candidate_->SdpMid());
  if (platform_candidate_->SdpMLineIndex())
    result.AddNumber("sdpMLineIndex", *platform_candidate_->SdpMLineIndex());
  result.AddString("usernameFragment", platform_candidate_->UsernameFragment());
  return result.ToScriptObject();
}

}  // namespace blink
