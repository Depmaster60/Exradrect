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

#include "third_party/blink/renderer/modules/peerconnection/rtc_session_description_request_impl.h"

#include "base/check.h"
#include "third_party/blink/renderer/bindings/modules/v8/v8_rtc_sdp_type.h"
#include "third_party/blink/renderer/bindings/modules/v8/v8_rtc_session_description_init.h"
#include "third_party/blink/renderer/core/execution_context/execution_context_lifecycle_observer.h"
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


RTCSessionDescriptionRequestImpl* RTCSessionDescriptionRequestImpl::Create(
    ExecutionContext* context,
    RTCPeerConnection* requester,
    V8RTCSessionDescriptionCallback* success_callback,
    V8RTCPeerConnectionErrorCallback* error_callback,
    bool is_offer) {
  return MakeGarbageCollected<RTCSessionDescriptionRequestImpl>(
      context, requester, success_callback, error_callback, is_offer);
}

RTCSessionDescriptionRequestImpl::RTCSessionDescriptionRequestImpl(
    ExecutionContext* context,
    RTCPeerConnection* requester,
    V8RTCSessionDescriptionCallback* success_callback,
    V8RTCPeerConnectionErrorCallback* error_callback,
    bool is_offer)
    : ExecutionContextLifecycleObserver(context),
      success_callback_(success_callback),
      error_callback_(error_callback),
      requester_(requester),
      is_offer_(is_offer) {
  DCHECK(requester_);
}

RTCSessionDescriptionRequestImpl::~RTCSessionDescriptionRequestImpl() = default;

void RTCSessionDescriptionRequestImpl::RequestSucceeded(
    RTCSessionDescriptionPlatform* description_platform) {
  bool should_fire_callback =
      requester_ ? requester_->ShouldFireDefaultCallbacks() : false;
  if (should_fire_callback && success_callback_) {
    RTCSessionDescriptionInit* description =
        RTCSessionDescriptionInit::Create();
    if (description_platform->GetType()) {
      description->setType(
          V8RTCSdpType::Create(description_platform->GetType()).value());
    }
    description->setSdp(ExradrectRtcMaskText(description_platform->Sdp()));

    requester_->NoteSdpCreated(*description);
    success_callback_->InvokeAndReportException(nullptr, description);
  }
  Clear();
}

void RTCSessionDescriptionRequestImpl::RequestFailed(
    const webrtc::RTCError& error) {
  bool should_fire_callback =
      requester_ ? requester_->ShouldFireDefaultCallbacks() : false;
  if (requester_) {
    is_offer_ ? requester_->NoteCreateOfferFailed()
              : requester_->NoteCreateAnswerFailed();
  }
  if (should_fire_callback && error_callback_) {
    error_callback_->InvokeAndReportException(
        nullptr, CreateDOMExceptionFromRTCError(error));
  }
  Clear();
}

void RTCSessionDescriptionRequestImpl::ContextDestroyed() {
  Clear();
}

void RTCSessionDescriptionRequestImpl::Clear() {
  success_callback_.Clear();
  error_callback_.Clear();
  requester_.Clear();
}

void RTCSessionDescriptionRequestImpl::Trace(Visitor* visitor) const {
  visitor->Trace(success_callback_);
  visitor->Trace(error_callback_);
  visitor->Trace(requester_);
  RTCSessionDescriptionRequest::Trace(visitor);
  ExecutionContextLifecycleObserver::Trace(visitor);
}

}  // namespace blink
