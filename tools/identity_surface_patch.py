"""Native CPU and Windows UA metadata shared by pages and worker contexts."""
CPU='third_party/blink/renderer/core/frame/navigator_concurrent_hardware.cc'
IDENTITY='components/embedder_support/user_agent_utils.cc'
TARGETS=(CPU,IDENTITY)
SWITCHES=('exradrect-hardware-concurrency','exradrect-platform')


def patch(relative,source,replace_once):
    if relative==CPU:
        source=replace_once(source,'#include "base/system/sys_info.h"',
            '#include "base/command_line.h"\n#include "base/strings/string_number_conversions.h"\n#include "base/system/sys_info.h"')
        before='unsigned NavigatorConcurrentHardware::hardwareConcurrency() const {\n'
        return replace_once(source,before,before+'''  // Exradrect native persona v1
  if (base::CommandLine::InitializedForCurrentProcess()) {
    int requested = 0;
    if (base::StringToInt(base::CommandLine::ForCurrentProcess()->GetSwitchValueASCII(
            "exradrect-hardware-concurrency"), &requested) &&
        requested >= 1 && requested <= 128) {
      return static_cast<unsigned>(requested);
    }
  }
''')
    if relative==IDENTITY:
        # Keep Chromium's own brand ordering, GREASE, and build version. Change
        # the shared metadata producer, rather than per-target DevTools state.
        before='  metadata.platform_version = GetPlatformVersion();\n  return metadata;'
        return replace_once(source,before,'''  metadata.platform_version = GetPlatformVersion();
  // Exradrect native persona v1
  const auto requested_platform = base::CommandLine::ForCurrentProcess()
                                      ->GetSwitchValueASCII("exradrect-platform");
  if (requested_platform == "windows10" || requested_platform == "windows11") {
    metadata.platform = "Windows";
    metadata.platform_version = requested_platform == "windows10" ? "10.0.0" : "15.0.0";
    metadata.architecture = "x86";
    metadata.bitness = "64";
    metadata.model.clear();
    metadata.mobile = false;
    metadata.wow64 = false;
    metadata.form_factors = {blink::kDesktopFormFactor};
  }
  return metadata;''')
    raise ValueError('Unexpected identity target')
