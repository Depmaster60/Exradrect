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

#include "third_party/blink/renderer/modules/peerconnection/rtc_session_description.h"

#include <optional>

#include "third_party/blink/renderer/bindings/core/v8/script_value.h"
#include "third_party/blink/renderer/bindings/core/v8/v8_object_builder.h"
#include "third_party/blink/renderer/bindings/modules/v8/v8_rtc_sdp_type.h"
#include "third_party/blink/renderer/bindings/modules/v8/v8_rtc_session_description_init.h"
#include "third_party/blink/renderer/core/execution_context/execution_context.h"
#include "third_party/blink/renderer/core/frame/web_feature.h"
#include "third_party/blink/renderer/platform/heap/garbage_collected.h"
#include "third_party/blink/renderer/platform/heap/visitor.h"
#include "third_party/blink/renderer/platform/instrumentation/use_counter.h"
#include "third_party/blink/renderer/platform/peerconnection/rtc_session_description_platform.h"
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


RTCSessionDescription* RTCSessionDescription::Create(
    ExecutionContext* context,
    const RTCSessionDescriptionInit* description_init_dict) {
  String type;
  if (description_init_dict->hasType()) {
    type = description_init_dict->type().AsString();
  } else {
    UseCounter::Count(context, WebFeature::kRTCSessionDescriptionInitNoType);
  }

  String sdp;
  if (description_init_dict->hasSdp())
    sdp = description_init_dict->sdp();
  else
    UseCounter::Count(context, WebFeature::kRTCSessionDescriptionInitNoSdp);

  return MakeGarbageCollected<RTCSessionDescription>(
      MakeGarbageCollected<RTCSessionDescriptionPlatform>(type, sdp));
}

RTCSessionDescription* RTCSessionDescription::Create(
    RTCSessionDescriptionPlatform* platform_session_description) {
  return MakeGarbageCollected<RTCSessionDescription>(
      platform_session_description);
}

RTCSessionDescription::RTCSessionDescription(
    RTCSessionDescriptionPlatform* platform_session_description)
    : platform_session_description_(platform_session_description) {}

std::optional<V8RTCSdpType> RTCSessionDescription::type() const {
  return V8RTCSdpType::Create(platform_session_description_->GetType());
}

void RTCSessionDescription::setType(std::optional<V8RTCSdpType> type) {
  platform_session_description_->SetType(
      type.has_value() ? type.value().AsString() : String());
}

String RTCSessionDescription::sdp() const {
  return ExradrectRtcMaskText(platform_session_description_->Sdp());
}

void RTCSessionDescription::setSdp(const String& sdp) {
  platform_session_description_->SetSdp(sdp);
}

ScriptObject RTCSessionDescription::toJSONForBinding(
    ScriptState* script_state) {
  V8ObjectBuilder result(script_state);
  result.AddStringOrNull("type", platform_session_description_->GetType());
  result.AddStringOrNull("sdp", sdp());
  return result.ToScriptObject();
}

RTCSessionDescriptionPlatform* RTCSessionDescription::WebSessionDescription() {
  return platform_session_description_.Get();
}

void RTCSessionDescription::Trace(Visitor* visitor) const {
  visitor->Trace(platform_session_description_);
  ScriptWrappable::Trace(visitor);
}

}  // namespace blink
