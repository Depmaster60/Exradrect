// Copyright 2014 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

#include "third_party/blink/renderer/core/frame/navigator_concurrent_hardware.h"

#include "base/command_line.h"
#include "base/strings/string_number_conversions.h"
#include "base/system/sys_info.h"

namespace blink {

unsigned NavigatorConcurrentHardware::hardwareConcurrency() const {
  // Exradrect native persona v1
  if (base::CommandLine::InitializedForCurrentProcess()) {
    int requested = 0;
    if (base::StringToInt(base::CommandLine::ForCurrentProcess()->GetSwitchValueASCII(
            "exradrect-hardware-concurrency"), &requested) &&
        requested >= 1 && requested <= 128) {
      return static_cast<unsigned>(requested);
    }
  }
  return static_cast<unsigned>(base::SysInfo::NumberOfProcessors());
}

}  // namespace blink
