package mm.core

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import java.nio.FloatBuffer
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sqrt

/*
 * Blur background (port of the Windows app's blur.py): the subject is found by U²-Net small (u2netp.onnx), the
 * user paints Keep sharp / Blur over its mistakes, and everything else is blurred. Strokes are kept as fractions
 * of the photo upright (its EXIF orientation applied, before a rotate/flip), so the same edit is replayed on the
 * screen-sized picture, on the full-size file and by the sync on OneDrive's copy.
 */

const val SUBJECT_SIDE = 320       // what the model looks at
const val BLUR_STRENGTH = 50       // the Strength slider when Blur is first opened
const val BLUR_EDGES = 25          // the Edges slider: how gently the subject fades into the blur (0 crisp .. 100 soft)
private const val MASK_SIDE = 1600 // the sharp/blurred map is soft: made no bigger than this, stretched over the photo
private const val SMALL_SIDE = 2400 // the background is blurred on a copy no bigger than this
private val MEAN = floatArrayOf(0.485f, 0.456f, 0.406f)
private val STD = floatArrayOf(0.229f, 0.224f, 0.225f)

/** One brush stroke: Keep sharp (keep) or Blur; radius = a fraction of the photo's longer side. */
data class BlurStroke(val keep: Boolean, val radius: Double, val points: List<Pair<Double, Double>>)

data class BlurEdit(val strength: Int = 0, val strokes: List<BlurStroke> = emptyList(), val edges: Int = BLUR_EDGES) {
    val unchanged get() = strength <= 0
}

/** How much each point is the subject (0..1), as the model saw it (side × side), stretched over any photo. */
class Subject(val side: Int, val values: FloatArray) {
    /** At fractions (fx, fy) of the photo. */
    fun at(fx: Double, fy: Double): Float = sample(values, side, side, fx * side - 0.5, fy * side - 0.5)
}

/** The model's input: the photo squeezed to 320 × 320 (each pixel the mean of its area), normalised, channels first. */
fun subjectInput(p: Pixels): FloatArray {
    val n = SUBJECT_SIDE
    val out = FloatArray(3 * n * n)
    for (oy in 0 until n) {
        val y0 = oy * p.height / n; val y1 = max(y0 + 1, (oy + 1) * p.height / n)
        for (ox in 0 until n) {
            val x0 = ox * p.width / n; val x1 = max(x0 + 1, (ox + 1) * p.width / n)
            var r = 0L; var g = 0L; var b = 0L
            for (y in y0 until y1) for (x in x0 until x1) {
                val c = p.argb[y * p.width + x]
                r += (c shr 16) and 0xFF; g += (c shr 8) and 0xFF; b += c and 0xFF
            }
            val count = ((y1 - y0) * (x1 - x0)).toFloat() * 255f
            val i = oy * n + ox
            out[i] = (r / count - MEAN[0]) / STD[0]
            out[n * n + i] = (g / count - MEAN[1]) / STD[1]
            out[2 * n * n + i] = (b / count - MEAN[2]) / STD[2]
        }
    }
    return out
}

/** The model's answer, stretched to 0..1 (as blur.find_subject). */
fun subjectFrom(raw: FloatArray, side: Int = SUBJECT_SIDE): Subject {
    val low = raw.min(); val high = raw.max()
    val values = if (high - low > 1e-6f) FloatArray(raw.size) { (raw[it] - low) / (high - low) } else FloatArray(raw.size)
    return Subject(side, values)
}

/** Runs u2netp.onnx (ONNX Runtime: the same calls on a phone and on a PC). */
class SubjectFinder(model: ByteArray) : AutoCloseable {
    private val env = OrtEnvironment.getEnvironment()
    private val session = env.createSession(model, OrtSession.SessionOptions())

    fun find(p: Pixels): Subject {
        val n = SUBJECT_SIDE.toLong()
        OnnxTensor.createTensor(env, FloatBuffer.wrap(subjectInput(p)), longArrayOf(1, 3, n, n)).use { input ->
            session.run(mapOf(session.inputNames.first() to input)).use { result ->
                val out = (result.get(0) as OnnxTensor).floatBuffer
                val raw = FloatArray(SUBJECT_SIDE * SUBJECT_SIDE)
                out.get(raw)
                return subjectFrom(raw)
            }
        }
    }

    override fun close() = session.close()
}

/** How far the sharp/blurred border is softened, in pixels (blur.edge_sigma: Edges 0 = 0.1% of the longer side .. 100 = 1.6%). */
fun edgeSigma(longer: Int, edges: Int) = max(0.5, longer * (0.001 + edges / 100.0 * 0.015))

/** The subject with the strokes painted over it (1 = sharp), w × h, its edge softened (Edges; blur.mask). */
fun blurMask(w: Int, h: Int, subject: Subject, strokes: List<BlurStroke>, edges: Int = BLUR_EDGES): FloatArray {
    val m = FloatArray(w * h)
    for (y in 0 until h) for (x in 0 until w) m[y * w + x] = subject.at((x + 0.5) / w, (y + 0.5) / h)
    val longer = max(w, h)
    for (s in strokes) {
        val value = if (s.keep) 1f else 0f
        val r = max(0.5, s.radius * longer)
        val pts = s.points.map { (fx, fy) -> fx * w to fy * h }
        val segments = if (pts.size == 1) listOf(pts[0] to pts[0]) else pts.zipWithNext()
        for ((a, b) in segments) {
            val left = max(0, (min(a.first, b.first) - r - 1).toInt()); val right = min(w - 1, (max(a.first, b.first) + r + 1).toInt())
            val top = max(0, (min(a.second, b.second) - r - 1).toInt()); val bottom = min(h - 1, (max(a.second, b.second) + r + 1).toInt())
            for (y in top..bottom) for (x in left..right) {
                val cover = (r + 0.5 - distance(x.toDouble(), y.toDouble(), a, b)).coerceIn(0.0, 1.0).toFloat()
                if (cover > 0f) m[y * w + x] = m[y * w + x] * (1 - cover) + value * cover
            }
        }
    }
    val soft = gaussian(m, w, h, edgeSigma(longer, edges))
    for (i in soft.indices) soft[i] = soft[i].coerceIn(0f, 1f)
    return soft
}

/**
 * The background blurred (blur.apply_blur): only the background's own colours are blurred, so the subject doesn't
 * bleed into it. A strong blur is smooth, so it's done on a smaller copy and stretched back (a 12 MP photo stays quick).
 */
fun applyBlur(p: Pixels, blur: BlurEdit?, subject: Subject): Pixels {
    if (blur == null || blur.unchanged) return p
    val w = p.width; val h = p.height; val longer = max(w, h)
    val km = max(1.0, longer / MASK_SIDE.toDouble())
    val mw = max(1, (w / km).roundToInt()); val mh = max(1, (h / km).roundToInt())
    val mask = blurMask(mw, mh, subject, blur.strokes, blur.edges)
    val mx = mw.toDouble() / w; val my = mh.toDouble() / h
    fun sharp(x: Int, y: Int) = sample(mask, mw, mh, (x + 0.5) * mx - 0.5, (y + 0.5) * my - 0.5)

    val sigma = max(0.5, blur.strength / 100.0 * 0.025 * longer)
    val k = max(1.0, max(sigma / 4, longer / SMALL_SIDE.toDouble()))
    val sw = max(1, (w / k).roundToInt()); val sh = max(1, (h / k).roundToInt())
    val n = sw * sh
    // the small copy: each of its pixels the mean of its area (colours weighted by how much is background, and plain)
    val spread = Array(3) { FloatArray(n) }; val plain = Array(3) { FloatArray(n) }
    val weight = FloatArray(n); val count = FloatArray(n)
    for (y in 0 until h) {
        val row = min(sh - 1, y * sh / h) * sw
        for (x in 0 until w) {
            val i = row + min(sw - 1, x * sw / w)
            val c = p.argb[y * w + x]
            val back = 1f - sharp(x, y)
            val r = ((c shr 16) and 0xFF).toFloat(); val g = ((c shr 8) and 0xFF).toFloat(); val b = (c and 0xFF).toFloat()
            spread[0][i] += r * back; spread[1][i] += g * back; spread[2][i] += b * back
            plain[0][i] += r; plain[1][i] += g; plain[2][i] += b
            weight[i] += back; count[i] += 1f
        }
    }
    for (i in 0 until n) {
        val c = max(1f, count[i])
        for (ch in 0..2) { spread[ch][i] /= c; plain[ch][i] /= c }
        weight[i] /= c
    }
    val s = sigma / k
    val wt = gaussian(weight, sw, sh, s)
    val colour = Array(3) { ch ->
        val sp = gaussian(spread[ch], sw, sh, s); val pl = gaussian(plain[ch], sw, sh, s)
        FloatArray(n) { if (wt[it] > 1e-3f) sp[it] / wt[it] else pl[it] }
    }
    val fx = sw.toDouble() / w; val fy = sh.toDouble() / h
    val out = IntArray(w * h)
    for (y in 0 until h) {
        val sy = (y + 0.5) * fy - 0.5
        for (x in 0 until w) {
            val c = p.argb[y * w + x]
            val m = sharp(x, y)
            val sx = (x + 0.5) * fx - 0.5
            fun mix(shift: Int, ch: Int): Int {
                val v = ((c shr shift) and 0xFF) * m + sample(colour[ch], sw, sh, sx, sy) * (1 - m)
                return v.roundToInt().coerceIn(0, 255)
            }
            out[y * w + x] = (c and -0x1000000) or (mix(16, 0) shl 16) or (mix(8, 1) shl 8) or mix(0, 2)
        }
    }
    return Pixels(w, h, out)
}

// ------------------------------------------------------------------ helpers

/** a (aw × ah) at (sx, sy) in its own pixels, between the four nearest (OpenCV's linear resize). */
private fun sample(a: FloatArray, aw: Int, ah: Int, sx: Double, sy: Double): Float {
    val x = sx.coerceIn(0.0, aw - 1.0); val y = sy.coerceIn(0.0, ah - 1.0)
    val x0 = x.toInt(); val y0 = y.toInt()
    val x1 = min(x0 + 1, aw - 1); val y1 = min(y0 + 1, ah - 1)
    val tx = (x - x0).toFloat(); val ty = (y - y0).toFloat()
    val top = a[y0 * aw + x0] * (1 - tx) + a[y0 * aw + x1] * tx
    val bottom = a[y1 * aw + x0] * (1 - tx) + a[y1 * aw + x1] * tx
    return top * (1 - ty) + bottom * ty
}

private fun distance(x: Double, y: Double, a: Pair<Double, Double>, b: Pair<Double, Double>): Double {
    val dx = b.first - a.first; val dy = b.second - a.second
    val len = dx * dx + dy * dy
    val t = if (len == 0.0) 0.0 else (((x - a.first) * dx + (y - a.second) * dy) / len).coerceIn(0.0, 1.0)
    val px = a.first + t * dx - x; val py = a.second + t * dy - y
    return sqrt(px * px + py * py)
}

/** A Gaussian blur of one channel (three box blurs, as gaussianBlur). */
private fun gaussian(a: FloatArray, w: Int, h: Int, sigma: Double): FloatArray {
    val passes = 3
    var wl = sqrt(12 * sigma * sigma / passes + 1).toInt(); if (wl % 2 == 0) wl--
    val m = ((12 * sigma * sigma - passes * wl * wl - 4 * passes * wl - 3 * passes) / (-4 * wl - 4)).roundToInt()
    var cur = a
    for (pass in 0 until passes) cur = box(cur, w, h, ((if (pass < m) wl else wl + 2) - 1) / 2)
    return if (cur === a) a.copyOf() else cur
}

private fun box(a: FloatArray, w: Int, h: Int, r: Int): FloatArray {
    if (r <= 0) return a
    val tmp = FloatArray(w * h); val out = FloatArray(w * h)
    val win = (2 * r + 1).toFloat()
    for (pass in 0..1) {
        val src = if (pass == 0) a else tmp
        val dst = if (pass == 0) tmp else out
        val lines = if (pass == 0) h else w
        val len = if (pass == 0) w else h
        val step = if (pass == 0) 1 else w
        for (line in 0 until lines) {
            val start = if (pass == 0) line * w else line
            var sum = 0f
            for (j in -r..r) sum += src[start + j.coerceIn(0, len - 1) * step]
            for (j in 0 until len) {
                dst[start + j * step] = sum / win
                sum += src[start + min(j + r + 1, len - 1) * step] - src[start + max(j - r, 0) * step]
            }
        }
    }
    return out
}
