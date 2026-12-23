package dev.digonto.images

import android.content.ContentValues
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.RectF
import android.net.Uri
import android.os.Environment
import android.provider.MediaStore
import androidx.exifinterface.media.ExifInterface

/** the settings of one edit; applying them to the original makes the result (nothing is lost until you save) */
data class Look(
    val turns: Int = 0,                  // quarter turns clockwise
    val flipH: Boolean = false,
    val crop: RectF = RectF(0f, 0f, 1f, 1f),   // part of the turned picture, 0..1
    val bright: Float = 0f,              // -1..1
    val contrast: Float = 0f,            // -1..1
    val saturation: Float = 0f,          // -1..1
    val warmth: Float = 0f,              // -1..1
    val filter: String = "None",
)

object Edit {
    val FILTERS = listOf("None", "Black & white", "Sepia", "Vivid", "Fade", "Cool", "Warm", "Noir")

    /** the colour changes as one 4x5 matrix (plain math: unit-tested) */
    fun colorMatrix(l: Look): FloatArray {
        val cm = ColorMatrix()
        val s = 1f + l.saturation
        cm.setSaturation(s.coerceAtLeast(0f))
        val c = 1f + l.contrast
        val b = l.bright * 80f
        val t = (1f - c) * 128f + b
        cm.postConcat(ColorMatrix(floatArrayOf(c, 0f, 0f, 0f, t, 0f, c, 0f, 0f, t, 0f, 0f, c, 0f, t, 0f, 0f, 0f, 1f, 0f)))
        val w = l.warmth * 30f
        cm.postConcat(ColorMatrix(floatArrayOf(1f, 0f, 0f, 0f, w, 0f, 1f, 0f, 0f, 0f, 0f, 0f, 1f, 0f, -w, 0f, 0f, 0f, 1f, 0f)))
        filterMatrix(l.filter)?.let { cm.postConcat(it) }
        return cm.array
    }

    private fun filterMatrix(name: String): ColorMatrix? = when (name) {
        "Black & white" -> ColorMatrix().apply { setSaturation(0f) }
        "Noir" -> ColorMatrix().apply {
            setSaturation(0f)
            postConcat(ColorMatrix(floatArrayOf(1.35f, 0f, 0f, 0f, -45f, 0f, 1.35f, 0f, 0f, -45f, 0f, 0f, 1.35f, 0f, -45f, 0f, 0f, 0f, 1f, 0f)))
        }
        "Sepia" -> ColorMatrix(floatArrayOf(0.393f, 0.769f, 0.189f, 0f, 0f, 0.349f, 0.686f, 0.168f, 0f, 0f, 0.272f, 0.534f, 0.131f, 0f, 0f, 0f, 0f, 0f, 1f, 0f))
        "Vivid" -> ColorMatrix().apply { setSaturation(1.45f) }
        "Fade" -> ColorMatrix(floatArrayOf(0.85f, 0f, 0f, 0f, 30f, 0f, 0.85f, 0f, 0f, 30f, 0f, 0f, 0.85f, 0f, 30f, 0f, 0f, 0f, 1f, 0f))
        "Cool" -> ColorMatrix(floatArrayOf(0.95f, 0f, 0f, 0f, 0f, 0f, 1f, 0f, 0f, 5f, 0f, 0f, 1.1f, 0f, 18f, 0f, 0f, 0f, 1f, 0f))
        "Warm" -> ColorMatrix(floatArrayOf(1.1f, 0f, 0f, 0f, 15f, 0f, 1f, 0f, 0f, 5f, 0f, 0f, 0.9f, 0f, -10f, 0f, 0f, 0f, 1f, 0f))
        else -> null
    }

    /** turn + flip, then crop, then colours */
    fun apply(src: Bitmap, l: Look): Bitmap {
        val m = Matrix().apply {
            if (l.flipH) postScale(-1f, 1f)
            postRotate(90f * l.turns)
        }
        val turned = Bitmap.createBitmap(src, 0, 0, src.width, src.height, m, true)
        val cx = (l.crop.left * turned.width).toInt().coerceIn(0, turned.width - 1)
        val cy = (l.crop.top * turned.height).toInt().coerceIn(0, turned.height - 1)
        val cw = (l.crop.width() * turned.width).toInt().coerceIn(1, turned.width - cx)
        val ch = (l.crop.height() * turned.height).toInt().coerceIn(1, turned.height - cy)
        val cropped = Bitmap.createBitmap(turned, cx, cy, cw, ch)
        val out = Bitmap.createBitmap(cw, ch, Bitmap.Config.ARGB_8888)
        Canvas(out).drawBitmap(cropped, 0f, 0f, Paint(Paint.FILTER_BITMAP_FLAG).apply { colorFilter = ColorMatrixColorFilter(colorMatrix(l)) })
        return out
    }

    /** a picture, turned the way the camera meant (EXIF), at most maxSide pixels on the long side */
    fun load(ctx: Context, uri: Uri, maxSide: Int): Bitmap? {
        val cr = ctx.contentResolver
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        cr.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, o) } ?: return null
        var sample = 1
        while (maxOf(o.outWidth, o.outHeight) / sample > maxSide * 2) sample *= 2
        val bmp = cr.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inSampleSize = sample }) } ?: return null
        val rot = try {
            cr.openInputStream(uri)?.use { ExifInterface(it).rotationDegrees } ?: 0
        } catch (_: Exception) { 0 }
        var b = if (rot != 0) Bitmap.createBitmap(bmp, 0, 0, bmp.width, bmp.height, Matrix().apply { postRotate(rot.toFloat()) }, true) else bmp
        val long = maxOf(b.width, b.height)
        if (long > maxSide) {
            val f = maxSide.toFloat() / long
            b = Bitmap.createScaledBitmap(b, (b.width * f).toInt(), (b.height * f).toInt(), true)
        }
        return b
    }

    fun save(ctx: Context, bmp: Bitmap, name: String, png: Boolean, quality: Int = 92): Uri? {
        val v = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, name + if (png) ".png" else ".jpg")
            put(MediaStore.MediaColumns.MIME_TYPE, if (png) "image/png" else "image/jpeg")
            put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/Digonto Images")
        }
        val uri = ctx.contentResolver.insert(MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY), v) ?: return null
        ctx.contentResolver.openOutputStream(uri)?.use { bmp.compress(if (png) Bitmap.CompressFormat.PNG else Bitmap.CompressFormat.JPEG, quality, it) }
        return uri
    }

    /** a crop box with a fixed shape (width / height of the picture as shown), centred and as big as fits */
    fun ratioBox(picW: Int, picH: Int, ratio: Float?): RectF {
        val (l, t, r, b) = box(picW, picH, ratio)
        return RectF(l, t, r, b)
    }

    /** the same as plain numbers: left, top, right, bottom in 0..1 (unit-tested) */
    fun box(picW: Int, picH: Int, ratio: Float?): List<Float> {
        if (ratio == null || picW <= 0 || picH <= 0) return listOf(0f, 0f, 1f, 1f)
        val pr = picW.toFloat() / picH
        return if (ratio > pr) { val h = pr / ratio; listOf(0f, (1 - h) / 2, 1f, (1 + h) / 2) }
               else { val w = ratio / pr; listOf((1 - w) / 2, 0f, (1 + w) / 2, 1f) }
    }
}
