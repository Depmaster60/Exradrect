"""Opt-in native opaque RGBA8 canvas readback/export privacy; no JS injection."""
HEADER='third_party/blink/renderer/platform/graphics/image_data_buffer.h'
BUFFER='third_party/blink/renderer/platform/graphics/image_data_buffer.cc'
READ='third_party/blink/renderer/modules/canvas/canvas2d/base_rendering_context_2d.cc'
BLOB='third_party/blink/renderer/core/html/canvas/canvas_async_blob_creator.cc'
TARGETS=(HEADER,BUFFER,READ,BLOB)
SWITCHES=('exradrect-canvas-noise',)

CODE='''
// Exradrect native persona v1
namespace {
uint32_t ExradrectCanvasSeed() {
  if (!base::CommandLine::InitializedForCurrentProcess()) return 0;
  const auto* command = base::CommandLine::ForCurrentProcess();
  const auto seed = command->GetSwitchValueASCII("exradrect-privacy-seed");
  if (!command->HasSwitch("exradrect-canvas-noise") || seed.size() != 32) return 0;
  uint32_t state = 2166136261u;
  for (unsigned char c : seed) state = (state ^ c) * 16777619u;
  return state ? state : 1;
}
}  // namespace

bool ImageDataBuffer::CanvasPrivacyEnabled() { return ExradrectCanvasSeed() != 0; }

void ImageDataBuffer::ApplyCanvasPrivacyNoise(const SkPixmap& pixels, int ox, int oy) {
  const uint32_t seed = ExradrectCanvasSeed();
  if (!seed || !pixels.addr() ||
      (pixels.colorType() != kRGBA_8888_SkColorType &&
       pixels.colorType() != kBGRA_8888_SkColorType)) return;
  const int red = pixels.colorType() == kRGBA_8888_SkColorType ? 0 : 2;
  auto bytes = gfx::SkPixmapToWritableSpan(pixels);
  const size_t width_bytes = static_cast<size_t>(pixels.width()) * 4u;
  for (int y = 0; y < pixels.height(); ++y) {
    auto row = bytes.subspan(static_cast<size_t>(y) * pixels.rowBytes(), width_bytes);
    for (int x = 0; x < pixels.width(); ++x) {
      auto pixel = row.subspan(static_cast<size_t>(x) * 4u, size_t{4});
      // Preserve alpha, transparent pixels, grayscale, and float/HDR formats.
      if (pixel[3] != 255 || (pixel[0] == pixel[1] && pixel[1] == pixel[2])) continue;
      uint32_t state = seed ^ ((static_cast<uint32_t>(x) + static_cast<uint32_t>(ox)) * 0x9e3779b9u)
                            ^ ((static_cast<uint32_t>(y) + static_cast<uint32_t>(oy)) * 0x85ebca6bu);
      state ^= state >> 16; state *= 0x7feb352du; state ^= state >> 15;
      for (int channel = 0; channel < 3; ++channel) {
        const int index = channel == 1 ? 1 : (channel == 0 ? red : 2 - red);
        // Setting bits is idempotent: decoding/re-exporting does not stack noise.
        pixel[index] = (pixel[index] & 0xfeu) | ((state >> channel) & 1u);
      }
    }
  }
}

void ImageDataBuffer::ApplyCanvasPrivacyCopy() {
  if (!is_valid_ || !CanvasPrivacyEnabled()) return;
  const auto info = pixmap_.info();
  const auto stride = info.minRowBytes();
  const auto size = info.computeByteSize(stride);
  if (SkImageInfo::ByteSizeOverflowed(size)) { is_valid_ = false; return; }
  auto storage = SkData::MakeUninitialized(size);
  if (!storage || !pixmap_.readPixels(info, storage->writable_data(), stride)) {
    is_valid_ = false; return;
  }
  pixmap_.reset(info, storage->writable_data(), stride);
  ApplyCanvasPrivacyNoise(pixmap_);
  retained_image_ = SkImages::RasterFromData(info, std::move(storage), stride);
  if (!retained_image_) { pixmap_.reset(); is_valid_ = false; }
}
'''


def patch(relative,source,replace):
    if relative==HEADER:
        source=replace(source,'  base::span<const uint8_t> PixelData() const;',
            '  // Exradrect native persona v1\n  static bool CanvasPrivacyEnabled();\n  static void ApplyCanvasPrivacyNoise(const SkPixmap&, int ox = 0, int oy = 0);\n  base::span<const uint8_t> PixelData() const;')
        return replace(source,'  bool IsValid() { return is_valid_; }','  void ApplyCanvasPrivacyCopy();\n  bool IsValid() { return is_valid_; }')
    if relative==BUFFER:
        source=replace(source,'#include "base/compiler_specific.h"','#include "base/command_line.h"\n#include "base/compiler_specific.h"')
        source=replace(source,'namespace blink {','namespace blink {\n'+CODE)
        source=replace(source,'  is_valid_ = true;\n}', '  is_valid_ = true;\n  ApplyCanvasPrivacyCopy();\n}')
        return replace(source,'  // Any color space or alpha conversion should have been performed by the',
            '  ApplyCanvasPrivacyCopy();\n  // Any color space or alpha conversion should have been performed by the')
    if relative==READ:
        source=replace(source,'#include "third_party/blink/renderer/modules/canvas/canvas2d/base_rendering_context_2d.h"',
            '#include "third_party/blink/renderer/modules/canvas/canvas2d/base_rendering_context_2d.h"\n#include "third_party/blink/renderer/platform/graphics/image_data_buffer.h"')
        return replace(source,'  return image_data;\n}\n\nvoid BaseRenderingContext2D::putImageData(',
            '  // Exradrect native persona v1\n  ImageDataBuffer::ApplyCanvasPrivacyNoise(image_data->GetSkPixmap(), sx, sy);\n  return image_data;\n}\n\nvoid BaseRenderingContext2D::putImageData(')
    if relative==BLOB:
        before='    if (skia_image_->peekPixels(&src_data_)) {'
        after='''    // Exradrect native persona v1
    if (ImageDataBuffer::CanvasPrivacyEnabled()) {
      SkBitmap copy;
      if (copy.tryAllocPixels(skia_image_->imageInfo()) &&
          skia_image_->readPixels(copy.pixmap(), 0, 0)) {
        ImageDataBuffer::ApplyCanvasPrivacyNoise(copy.pixmap());
        copy.setImmutable();
        skia_image_ = copy.asImage();
      } else {
        skia_image_ = nullptr;
      }
    }
    if (skia_image_ && skia_image_->peekPixels(&src_data_)) {'''
        return replace(source,before,after)
    raise ValueError('Unexpected canvas target')
