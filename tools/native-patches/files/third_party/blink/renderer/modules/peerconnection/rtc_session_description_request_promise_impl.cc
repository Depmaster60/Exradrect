// Copyright 2016 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

#include "third_party/blink/renderer/modules/peerconnection/rtc_session_description_request_promise_impl.h"

#include "base/check.h"
#include "third_party/blink/renderer/bindings/core/v8/script_promise_resolver.h"
#include "third_party/blink/renderer/bindings/modules/v8/v8_rtc_sdp_type.h"
#include "third_party/blink/renderer/bindings/modules/v8/v8_rtc_session_description_init.h"
#include "third_party/blink/renderer/modules/peerconnection/rtc_error_util.h"
#include "third_party/blink/renderer/modules/peerconnection/rtc_peer_connection.h"
#include "third_party/blink/renderer/modules/peerconnection/rtc_session_description.h"
#include "third_party/blink/renderer/platform/heap/garbage_collected.h"
#include "third_party/blink/renderer/platform/heap/visitor.h"
#include "third_party/blink/renderer/platform/peerconnection/rtc_session_description_platform.h"
#include "third_party/blink/renderer/platform/peerconnection/rtc_session_description_request.h"
#include "third_party/webrtc/api/rtc_error.h"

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


RTCSessionDescriptionRequestPromiseImpl*
RTCSessionDescriptionRequestPromiseImpl::Create(
    RTCPeerConnection* requester,
    ScriptPromiseResolver<RTCSessionDescriptionInit>* resolver,
    bool is_offer) {
  return MakeGarbageCollected<RTCSessionDescriptionRequestPromiseImpl>(
      requester, resolver, is_offer);
}

RTCSessionDescriptionRequestPromiseImpl::
    RTCSessionDescriptionRequestPromiseImpl(
        RTCPeerConnection* requester,
        ScriptPromiseResolver<RTCSessionDescriptionInit>* resolver,
        bool is_offer)
    : requester_(requester), resolver_(resolver), is_offer_(is_offer) {
  DCHECK(requester_);
  DCHECK(resolver_);
}

RTCSessionDescriptionRequestPromiseImpl::
    ~RTCSessionDescriptionRequestPromiseImpl() = default;

void RTCSessionDescriptionRequestPromiseImpl::RequestSucceeded(
    RTCSessionDescriptionPlatform* platform_session_description) {
  if (requester_ && requester_->ShouldFireDefaultCallbacks()) {
    auto* description = RTCSessionDescriptionInit::Create();
    description->setType(
        V8RTCSdpType::Create(platform_session_description->GetType()).value());
    description->setSdp(ExradrectRtcMaskText(platform_session_description->Sdp()));
    requester_->NoteSdpCreated(*description);
    resolver_->Resolve(description);
  } else {
    // This is needed to have the resolver release its internal resources
    // while leaving the associated promise pending as specified.
    resolver_->Detach();
  }

  Clear();
}

void RTCSessionDescriptionRequestPromiseImpl::RequestFailed(
    const webrtc::RTCError& error) {
  if (requester_) {
    is_offer_ ? requester_->NoteCreateOfferFailed()
              : requester_->NoteCreateAnswerFailed();
    if (requester_->ShouldFireDefaultCallbacks()) {
      RejectPromiseFromRTCError(error, resolver_);
    } else {
      // This is needed to have the resolver release its internal resources
      // while leaving the associated promise pending as specified.
      resolver_->Detach();
    }
  } else {
    // This is needed to have the resolver release its internal resources
    // while leaving the associated promise pending as specified.
    resolver_->Detach();
  }

  Clear();
}

void RTCSessionDescriptionRequestPromiseImpl::Clear() {
  requester_.Clear();
}

void RTCSessionDescriptionRequestPromiseImpl::Trace(Visitor* visitor) const {
  visitor->Trace(resolver_);
  visitor->Trace(requester_);
  RTCSessionDescriptionRequest::Trace(visitor);
}

}  // namespace blink
