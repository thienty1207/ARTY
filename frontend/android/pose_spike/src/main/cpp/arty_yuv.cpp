// JNI bridge from the SPEC-003 pose spike to libyuv (ADR-028). Test code only: this library is
// built only with -Party.poseSpike=true and is in no app build.
//
// The output is an ARGB_8888 bitmap, whose bytes in memory are R, G, B, A. libyuv calls that order
// ABGR, so U and V are passed swapped with the mirrored (Yvu) matrix, exactly as libyuv's own
// Android420ToABGR does for BT.601.

#include <android/bitmap.h>
#include <jni.h>

#include <cstddef>
#include <cstdint>
#include <string>

#include "libyuv/convert_argb.h"
#include "libyuv/cpu_id.h"
#include "libyuv/rotate.h"
#include "libyuv/version.h"

namespace {

// Errors, as negative results; Kotlin reports them as one stable code with this number.
constexpr jint kBadBuffer = -1;    // not a direct buffer, or too small for the output
constexpr jint kBadPlane = -2;     // a plane is too small for the frame's size and strides
constexpr jint kBadArgument = -3;  // size, crop, matrix, rotation or pixel stride
constexpr jint kBadBitmap = -4;    // not ARGB_8888, the wrong size, or cannot be locked
constexpr jint kLibyuv = -5;       // libyuv reported a failure
constexpr jint kCannotRotate = -6; // a chroma layout libyuv cannot rotate (Kotlin converts it)

// The chroma layout the decoder delivered, as libyuv's Android420 functions decide it.
constexpr jint kI420 = 0;
constexpr jint kNV21 = 1;
constexpr jint kNV12 = 2;
constexpr jint kOtherInterleave = 3;

struct Plane {
  uint8_t* data = nullptr;
  int64_t size = 0;
};

Plane direct(JNIEnv* env, jobject buffer) {
  auto* data = static_cast<uint8_t*>(env->GetDirectBufferAddress(buffer));
  const jlong size = env->GetDirectBufferCapacity(buffer);
  if (data == nullptr || size < 0) return {};
  return {data, size};
}

// Whether `plane` holds `rows` rows of `columns` samples, `step` bytes apart and `stride` bytes per
// row, from `offset`.
bool holds(const Plane& plane, int64_t offset, int64_t stride, int64_t step, int64_t columns,
           int64_t rows) {
  const int64_t row_bytes = (columns - 1) * step + 1;
  return offset >= 0 && stride >= row_bytes && offset + (rows - 1) * stride + row_bytes <= plane.size;
}

struct Source {
  const uint8_t* y = nullptr;
  const uint8_t* u = nullptr;
  const uint8_t* v = nullptr;
  jint layout = kI420;
};

// Checks the cropped planes and points at their first sample. An odd crop offset is refused: two
// pixels share one chroma sample, so a pointer cannot express it (Kotlin converts those frames).
jint locate(JNIEnv* env, jobject y, jint y_stride, jobject u, jobject v, jint uv_stride,
            jint uv_step, jint crop_left, jint crop_top, jint width, jint height, Source* out) {
  if (width <= 0 || height <= 0 || crop_left < 0 || crop_top < 0 || ((crop_left | crop_top) & 1) ||
      uv_step < 1 || y_stride <= 0 || uv_stride <= 0) {
    return kBadArgument;
  }
  const Plane ys = direct(env, y);
  const Plane us = direct(env, u);
  const Plane vs = direct(env, v);
  if (!ys.data || !us.data || !vs.data) return kBadBuffer;
  const int64_t chroma_width = (static_cast<int64_t>(width) + 1) / 2;
  const int64_t chroma_height = (static_cast<int64_t>(height) + 1) / 2;
  const int64_t y_offset = static_cast<int64_t>(crop_top) * y_stride + crop_left;
  const int64_t uv_offset = static_cast<int64_t>(crop_top / 2) * uv_stride +
                            static_cast<int64_t>(crop_left / 2) * uv_step;
  if (!holds(ys, y_offset, y_stride, 1, width, height) ||
      !holds(us, uv_offset, uv_stride, uv_step, chroma_width, chroma_height) ||
      !holds(vs, uv_offset, uv_stride, uv_step, chroma_width, chroma_height)) {
    return kBadPlane;
  }
  out->y = ys.data + y_offset;
  out->u = us.data + uv_offset;
  out->v = vs.data + uv_offset;
  const ptrdiff_t vu = out->v - out->u;
  out->layout = uv_step == 1 ? kI420 : vu == -1 ? kNV21 : vu == 1 ? kNV12 : kOtherInterleave;
  return 0;
}

// The order is ColorMatrix in Kotlin.
const struct libyuv::YuvConstants* mirrored(jint matrix) {
  switch (matrix) {
    case 0:
      return &libyuv::kYvuI601Constants;  // BT.601 limited
    case 1:
      return &libyuv::kYvuJPEGConstants;  // BT.601 full
    case 2:
      return &libyuv::kYvuH709Constants;  // BT.709 limited
    case 3:
      return &libyuv::kYvuF709Constants;  // BT.709 full
    default:
      return nullptr;
  }
}

// The bitmap's pixels while locked; unlocking marks the bitmap changed.
class Pixels {
 public:
  Pixels(JNIEnv* env, jobject bitmap, int width, int height) : env_(env), bitmap_(bitmap) {
    AndroidBitmapInfo info{};
    void* data = nullptr;
    if (AndroidBitmap_getInfo(env, bitmap, &info) != ANDROID_BITMAP_RESULT_SUCCESS ||
        info.format != ANDROID_BITMAP_FORMAT_RGBA_8888 ||
        info.width != static_cast<uint32_t>(width) || info.height != static_cast<uint32_t>(height) ||
        AndroidBitmap_lockPixels(env, bitmap, &data) != ANDROID_BITMAP_RESULT_SUCCESS) {
      return;
    }
    data_ = static_cast<uint8_t*>(data);
    stride_ = static_cast<int>(info.stride);
  }
  Pixels(const Pixels&) = delete;
  Pixels& operator=(const Pixels&) = delete;
  ~Pixels() {
    if (data_) AndroidBitmap_unlockPixels(env_, bitmap_);
  }
  uint8_t* data() const { return data_; }
  int stride() const { return stride_; }

 private:
  JNIEnv* env_;
  jobject bitmap_;
  uint8_t* data_ = nullptr;
  int stride_ = 0;
};

}  // namespace

extern "C" {

JNIEXPORT jint JNICALL Java_app_arty_posespike_Libyuv_version(JNIEnv*, jobject) {
  return LIBYUV_VERSION;
}

// The SIMD instruction sets libyuv may use on this CPU.
JNIEXPORT jstring JNICALL Java_app_arty_posespike_Libyuv_cpu(JNIEnv* env, jobject) {
  std::string names;
  const auto add = [&names](int flag, const char* name) {
    if (libyuv::TestCpuFlag(flag)) names.append(names.empty() ? "" : " ").append(name);
  };
#if defined(__x86_64__) || defined(__i386__)
  add(libyuv::kCpuHasSSSE3, "ssse3");
  add(libyuv::kCpuHasAVX2, "avx2");
  add(libyuv::kCpuHasAVX512BW, "avx512bw");
#elif defined(__aarch64__) || defined(__arm__)
  add(libyuv::kCpuHasNEON, "neon");
  add(libyuv::kCpuHasNeonI8MM, "i8mm");
  add(libyuv::kCpuHasSVE2, "sve2");
#endif
  return env->NewStringUTF(names.c_str());
}

// Converts without rotation. Returns the chroma layout, or a negative error.
JNIEXPORT jint JNICALL Java_app_arty_posespike_Libyuv_android420ToBitmap(
    JNIEnv* env, jobject, jobject y, jint y_stride, jobject u, jobject v, jint uv_stride,
    jint uv_step, jint crop_left, jint crop_top, jint width, jint height, jint matrix,
    jobject bitmap) {
  Source source;
  const jint located = locate(env, y, y_stride, u, v, uv_stride, uv_step, crop_left, crop_top,
                              width, height, &source);
  if (located < 0) return located;
  const auto* constants = mirrored(matrix);
  if (!constants) return kBadArgument;
  Pixels out(env, bitmap, width, height);
  if (!out.data()) return kBadBitmap;
  // V as U and U as V, with the mirrored matrix: R, G, B, A in memory.
  if (libyuv::Android420ToARGBMatrix(source.y, y_stride, source.v, uv_stride, source.u, uv_stride,
                                     uv_step, out.data(), out.stride(), constants, width,
                                     height) != 0) {
    return kLibyuv;
  }
  return source.layout;
}

// Rotates the cropped planes clockwise into a tightly packed I420 buffer (Y, then U, then V) of the
// rotated size. Returns the chroma layout, or a negative error.
JNIEXPORT jint JNICALL Java_app_arty_posespike_Libyuv_android420ToI420Rotated(
    JNIEnv* env, jobject, jobject y, jint y_stride, jobject u, jobject v, jint uv_stride,
    jint uv_step, jint crop_left, jint crop_top, jint width, jint height, jint rotation,
    jobject i420) {
  Source source;
  const jint located = locate(env, y, y_stride, u, v, uv_stride, uv_step, crop_left, crop_top,
                              width, height, &source);
  if (located < 0) return located;
  if (rotation != 90 && rotation != 180 && rotation != 270) return kBadArgument;
  if (source.layout == kOtherInterleave) return kCannotRotate;  // libyuv rotates I420, NV12, NV21
  const int out_width = rotation == 180 ? width : height;
  const int out_height = rotation == 180 ? height : width;
  const int chroma_width = (out_width + 1) / 2;
  const int64_t luma = static_cast<int64_t>(out_width) * out_height;
  const int64_t chroma = static_cast<int64_t>(chroma_width) * ((out_height + 1) / 2);
  const Plane out = direct(env, i420);
  if (!out.data || out.size < luma + 2 * chroma) return kBadBuffer;
  if (libyuv::Android420ToI420Rotate(source.y, y_stride, source.u, uv_stride, source.v, uv_stride,
                                     uv_step, out.data, out_width, out.data + luma, chroma_width,
                                     out.data + luma + chroma, chroma_width, width, height,
                                     static_cast<libyuv::RotationMode>(rotation)) != 0) {
    return kLibyuv;
  }
  return source.layout;
}

// Converts a tightly packed I420 buffer, as the rotation above writes it. Returns 0 or an error.
JNIEXPORT jint JNICALL Java_app_arty_posespike_Libyuv_i420ToBitmap(
    JNIEnv* env, jobject, jobject i420, jint width, jint height, jint matrix, jobject bitmap) {
  if (width <= 0 || height <= 0) return kBadArgument;
  const int chroma_width = (width + 1) / 2;
  const int64_t luma = static_cast<int64_t>(width) * height;
  const int64_t chroma = static_cast<int64_t>(chroma_width) * ((height + 1) / 2);
  const Plane in = direct(env, i420);
  if (!in.data || in.size < luma + 2 * chroma) return kBadBuffer;
  const auto* constants = mirrored(matrix);
  if (!constants) return kBadArgument;
  Pixels out(env, bitmap, width, height);
  if (!out.data()) return kBadBitmap;
  if (libyuv::I420ToARGBMatrix(in.data, width, in.data + luma + chroma, chroma_width,
                               in.data + luma, chroma_width, out.data(), out.stride(), constants,
                               width, height) != 0) {
    return kLibyuv;
  }
  return 0;
}

}  // extern "C"
