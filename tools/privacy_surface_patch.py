"""Independent opt-in native privacy changes, staged with the existing installer."""
SPEECH='third_party/blink/renderer/modules/speech/speech_synthesis.cc'
AUDIO='third_party/blink/renderer/modules/webaudio/offline_audio_context.cc'
FONT_CACHE='third_party/blink/renderer/platform/fonts/font_cache.cc'
FONT_ACCESS='third_party/blink/renderer/modules/font_access/font_access.cc'
TARGETS=(SPEECH,AUDIO,FONT_CACHE,FONT_ACCESS)
SWITCHES=('exradrect-privacy-seed','exradrect-audio-noise','exradrect-voice-language','exradrect-fonts')
MARKER='// Exradrect privacy surfaces v1'
FONT_FAMILIES=('arial','arial black','calibri','cambria','cambria math','candara','comic sans ms',
    'consolas','constantia','corbel','courier new','georgia','impact','lucida console',
    'segoe ui','segoe ui symbol','segoe ui emoji','segoe ui historic','segoe fluent icons',
    'tahoma','times new roman','trebuchet ms','verdana','webdings','symbol',
    'microsoft sans serif','microsoft yahei','microsoft jhenghei','simsun','nsimsun',
    'meiryo','yu gothic','malgun gothic','nirmala ui','leelawadee ui',
    'system-ui','sans-serif','serif','monospace','cursive','fantasy','-webkit-standard')


def allowed_font_code(expression,reject):
    names=',\n        '.join('"'+value+'"' for value in FONT_FAMILIES)
    return '''    // Exradrect privacy surfaces v1
    if (base::CommandLine::ForCurrentProcess()->GetSwitchValueASCII(
            "exradrect-fonts") == "windows-core") {
      const auto family = base::ToLowerASCII('''+expression+''');
      static const char* const kAllowedFamilies[] = {
        '''+names+'''};
      bool allowed = false;
      for (const char* candidate : kAllowedFamilies) {
        if (family == candidate) {
          allowed = true;
          break;
        }
      }
      if (!allowed) {
        '''+reject+'''
      }
    }
'''


def patch(relative,source,replace):
    if MARKER in source:return source
    if relative==SPEECH:
        source=replace(source,'#include <tuple>','#include <tuple>\n\n#include "base/command_line.h"\n#include "base/strings/string_util.h"')
        return replace(source,'  voice_list_.clear();\n  for (auto& mojom_voice : mojom_voices) {','''  // Exradrect privacy surfaces v1
  const auto* command_line = base::CommandLine::ForCurrentProcess();
  const auto language = command_line->GetSwitchValueASCII("exradrect-voice-language");
  if (language.size() == 2) {
    const auto seed = command_line->GetSwitchValueASCII("exradrect-privacy-seed");
    uint32_t state = 2166136261u;
    for (unsigned char character : seed) {
      state = (state ^ character) * 16777619u;
    }
    size_t count = 0;
    for (const auto& voice : mojom_voices) {
      const auto lang = base::ToLowerASCII(voice->lang.Utf8());
      if (lang.size() >= 2 && lang.substr(0, 2) == language) {
        ++count;
      }
    }
    Vector<mojom::blink::SpeechSynthesisVoicePtr> selected;
    if (count) {
      size_t index = state % count;
      for (auto& voice : mojom_voices) {
        const auto lang = base::ToLowerASCII(voice->lang.Utf8());
        if (lang.size() >= 2 && lang.substr(0, 2) == language) {
          if (index == 0) {
            voice->is_default = true;
            selected.push_back(std::move(voice));
            break;
          }
          --index;
        }
      }
    }
    mojom_voices = std::move(selected);
  }
  voice_list_.clear();
  for (auto& mojom_voice : mojom_voices) {''')
    if relative==AUDIO:
        source=replace(source,'#include "base/metrics/histogram_functions.h"','#include <cmath>\n\n#include "base/command_line.h"\n#include "base/metrics/histogram_functions.h"')
        return replace(source,'  CHECK(rendered_buffer);\n  // Keep the target queued','''  CHECK(rendered_buffer);
  // Exradrect privacy surfaces v1
  // Process once before exposing this completed buffer to any JS consumer.
  // Do not alter user-created buffers, silence or live audio capture/playback.
  const auto* command_line = base::CommandLine::ForCurrentProcess();
  const auto seed = command_line->GetSwitchValueASCII("exradrect-privacy-seed");
  if (command_line->HasSwitch("exradrect-audio-noise") && seed.size() == 32) {
    uint32_t initial = 2166136261u;
    for (unsigned char character : seed) {
      initial = (initial ^ character) * 16777619u;
    }
    for (unsigned channel = 0; channel < rendered_buffer->numberOfChannels();
         ++channel) {
      auto samples = rendered_buffer->getChannelData(channel)->AsSpan();
      uint32_t state = initial ^ (channel + 1);
      for (auto& sample : samples) {
        state ^= state << 13;
        state ^= state >> 17;
        state ^= state << 5;
        if (sample != 0.0f && std::isfinite(sample)) {
          const float noise = (static_cast<float>(state & 65535u) / 65535.0f -
                               0.5f) * 0.0000002f;
          sample += noise;
        }
      }
    }
  }
  // Keep the target queued''')
    if relative==FONT_CACHE:
        source=replace(source,'#include "base/byte_size.h"','#include "base/byte_size.h"\n#include "base/command_line.h"\n#include "base/strings/string_util.h"')
        return replace(source,'  TRACE_EVENT0("fonts", "FontCache::GetFontPlatformData");','''  TRACE_EVENT0("fonts", "FontCache::GetFontPlatformData");
  if (creation_params.CreationType() == FontFaceCreationType::kFamily) {
'''+allowed_font_code('creation_params.Family().Utf8()','return nullptr;')+'''  }''')
    if relative==FONT_ACCESS:
        source=replace(source,'#include "base/feature_list.h"','#include "base/command_line.h"\n#include "base/feature_list.h"\n#include "base/strings/string_util.h"')
        return replace(source,'  for (const auto& element : table.fonts()) {','  for (const auto& element : table.fonts()) {\n'+allowed_font_code('element.family()','continue;'))
    raise ValueError('Unknown privacy patch target')
