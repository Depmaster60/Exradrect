/*
 * Copyright (c) 2008, Google Inc. All rights reserved.
 * Copyright (C) 2009 Dirk Schulze <krit@webkit.org>
 * Copyright (C) 2010 Torch Mobile (Beijing) Co. Ltd. All rights reserved.
 *
 * Redistribution and use in source and binary forms, with or without
 * modification, are permitted provided that the following conditions are
 * met:
 *
 *     * Redistributions of source code must retain the above copyright
 * notice, this list of conditions and the following disclaimer.
 *     * Redistributions in binary form must reproduce the above
 * copyright notice, this list of conditions and the following disclaimer
 * in the documentation and/or other materials provided with the
 * distribution.
 *     * Neither the name of Google Inc. nor the names of its
 * contributors may be used to endorse or promote products derived from
 * this software without specific prior written permission.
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

#include "third_party/blink/renderer/platform/graphics/image_data_buffer.h"

#include "base/command_line.h"
#include "base/compiler_specific.h"
#include "base/logging.h"
#include "base/memory/ptr_util.h"
#include "base/types/optional_util.h"
#include "third_party/blink/renderer/platform/image-encoders/image_encoder_utils.h"
#include "third_party/blink/renderer/platform/wtf/text/base64.h"
#include "third_party/blink/renderer/platform/wtf/text/strcat.h"
#include "third_party/skia/include/core/SkImage.h"
#include "third_party/skia/include/core/SkSurface.h"
#include "ui/gfx/hdr_metadata.h"
#include "ui/gfx/skia_span_util.h"

namespace blink {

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


ImageDataBuffer::ImageDataBuffer(scoped_refptr<StaticBitmapImage> image) {
  if (!image)
    return;
  PaintImage paint_image = image->PaintImageForCurrentFrame();
  if (!paint_image || paint_image.IsPaintWorklet())
    return;

  SkImageInfo paint_image_info = paint_image.GetSkImageInfo();
  if (paint_image_info.isEmpty())
    return;

#if defined(MEMORY_SANITIZER)
  // Test if software SKImage has an initialized pixmap.
  SkPixmap pixmap;
  if (!paint_image.IsTextureBacked() &&
      paint_image.GetSwSkImage()->peekPixels(&pixmap)) {
    MSAN_CHECK_MEM_IS_INITIALIZED(pixmap.addr(), pixmap.computeByteSize());
  }
#endif

  hdr_metadata_ = image->GetHdrMetadata();
  const SkColorInfo target_color_info =
      ImageEncoderUtils::GetColorInfoForEncoder(paint_image_info.colorInfo(),
                                                hdr_metadata_);

  if (target_color_info != paint_image_info.colorInfo() ||
      paint_image.IsTextureBacked() || paint_image.IsLazyGenerated()) {
    // Unpremul is handled upfront, using readPixels, which will correctly clamp
    // premul color values that would otherwise cause overflows in the skia
    // encoder unpremul logic.
    const SkImageInfo info =
        SkImageInfo::Make(paint_image_info.dimensions(), target_color_info);
    const size_t row_bytes = info.minRowBytes();
    size_t size = info.computeByteSize(row_bytes);
    if (SkImageInfo::ByteSizeOverflowed(size))
      return;

    sk_sp<SkData> data = SkData::MakeUninitialized(size);
    pixmap_ = {info, data->writable_data(), info.minRowBytes()};
    if (!paint_image.readPixels(info, pixmap_.writable_addr(), row_bytes, 0,
                                0)) {
      pixmap_.reset();
      return;
    }
    MSAN_CHECK_MEM_IS_INITIALIZED(pixmap_.addr(), pixmap_.computeByteSize());
    retained_image_ =
        SkImages::RasterFromData(info, std::move(data), row_bytes);
  } else {
    retained_image_ = paint_image.GetSwSkImage();
    if (!retained_image_->peekPixels(&pixmap_))
      return;
    MSAN_CHECK_MEM_IS_INITIALIZED(pixmap_.addr(), pixmap_.computeByteSize());
  }
  is_valid_ = true;
  ApplyCanvasPrivacyCopy();
}

ImageDataBuffer::ImageDataBuffer(const SkPixmap& pixmap,
                                 const gfx::HDRMetadata& hdr_metadata)
    : pixmap_(pixmap),
      hdr_metadata_(hdr_metadata),
      is_valid_(pixmap_.addr() &&
                !gfx::Size(pixmap.width(), pixmap.height()).IsEmpty()) {
  ApplyCanvasPrivacyCopy();
  // Any color space or alpha conversion should have been performed by the
  // caller higher up in the stack (e.g. in CanvasAsyncBlobCreator).
  if (ImageEncoderUtils::GetColorInfoForEncoder(pixmap_.info().colorInfo(),
                                                hdr_metadata_) !=
      pixmap_.info().colorInfo()) {
    DLOG(WARNING) << "Encoding image without prior color space or alpha "
                     "conversion; precision or colors may be lost.";
  }
}

std::unique_ptr<ImageDataBuffer> ImageDataBuffer::Create(
    scoped_refptr<StaticBitmapImage> image) {
  std::unique_ptr<ImageDataBuffer> buffer =
      base::WrapUnique(new ImageDataBuffer(image));
  if (!buffer->IsValid())
    return nullptr;
  return buffer;
}

std::unique_ptr<ImageDataBuffer> ImageDataBuffer::Create(
    const SkPixmap& pixmap,
    const gfx::HDRMetadata& hdr_metadata) {
  std::unique_ptr<ImageDataBuffer> buffer =
      base::WrapUnique(new ImageDataBuffer(pixmap, hdr_metadata));
  if (!buffer->IsValid())
    return nullptr;
  return buffer;
}

base::span<const uint8_t> ImageDataBuffer::PixelData() const {
  DCHECK(is_valid_);
  return gfx::SkPixmapToSpan(pixmap_);
}

bool ImageDataBuffer::EncodeImage(const ImageEncodingMimeType mime_type,
                                  const double& quality,
                                  Vector<unsigned char>* encoded_image) const {
  std::optional<skhdr::Metadata> hdr_metadata =
      ImageEncoderUtils::ToSkHdrMetadata(hdr_metadata_);
  return ImageEncoder::Encode(encoded_image, pixmap_,
                              base::OptionalToPtr(hdr_metadata), mime_type,
                              quality);
}

String ImageDataBuffer::ToDataURL(const ImageEncodingMimeType mime_type,
                                  const double& quality) const {
  DCHECK(is_valid_);
  Vector<unsigned char> result;
  std::optional<skhdr::Metadata> hdr_metadata =
      ImageEncoderUtils::ToSkHdrMetadata(hdr_metadata_);
  if (!ImageEncoder::Encode(&result, pixmap_, base::OptionalToPtr(hdr_metadata),
                            mime_type, quality)) {
    return "data:,";
  }
  return StrCat({"data:", ImageEncoderUtils::MimeTypeName(mime_type),
                 ";base64,", Base64Encode(result)});
}

}  // namespace blink
