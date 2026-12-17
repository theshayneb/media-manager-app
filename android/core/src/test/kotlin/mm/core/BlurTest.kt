package mm.core

import java.io.File
import kotlin.math.hypot
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class BlurTest {
    /** A red disc (the subject) on grey with thin orange stripes (a busy background), w × h. */
    private fun scene(w: Int = 200, h: Int = 150): Pixels = Pixels(w, h, IntArray(w * h) { i ->
        val x = i % w; val y = i / w
        when {
            hypot(x - w / 2.0, y - h / 2.0) < h * 0.3 -> 0xFFCC2222.toInt()
            (x + y) % 8 < 2 -> 0xFFE0A030.toInt()
            else -> 0xFF808080.toInt()
        }
    })

    /** The disc as the subject (what the model would find). */
    private fun discSubject(w: Int = 200, h: Int = 150): Subject {
        val n = SUBJECT_SIDE
        return Subject(n, FloatArray(n * n) { i ->
            val fx = (i % n + 0.5) / n; val fy = (i / n + 0.5) / n
            if (hypot((fx - 0.5) * w, (fy - 0.5) * h) < h * 0.3) 1f else 0f
        })
    }

    private fun channelSpread(p: Pixels, x0: Int, y0: Int, x1: Int, y1: Int): Int {
        val reds = (y0 until y1).flatMap { y -> (x0 until x1).map { x -> (p.argb[y * p.width + x] shr 16) and 0xFF } }
        return reds.max() - reds.min()
    }

    @Test fun pointBackUndoesEveryTurn() {
        for (q in 0..3) for (m in listOf(false, true)) {
            val turn = Turn(q, m)
            val w = 4; val h = 3
            val src = Pixels(w, h, IntArray(w * h) { it })
            val turned = turn.apply(src)
            for (ty in 0 until turned.height) for (tx in 0 until turned.width) {
                val (fx, fy) = turn.pointBack((tx + 0.5) / turned.width, (ty + 0.5) / turned.height)
                val sx = (fx * w).toInt(); val sy = (fy * h).toInt()
                assertEquals(src.argb[sy * w + sx], turned.argb[ty * turned.width + tx], "$turn")
            }
        }
    }

    @Test fun theBackgroundIsBlurredAndTheSubjectKept() {
        val p = scene()
        val out = applyBlur(p, BlurEdit(BLUR_STRENGTH), discSubject())
        assertTrue(channelSpread(p, 5, 5, 30, 30) > 80)       // stripes before
        assertTrue(channelSpread(out, 5, 5, 30, 30) < 25)     // smooth after
        assertEquals(p.argb[75 * 200 + 100], out.argb[75 * 200 + 100])  // the disc's middle untouched
        val red = (out.argb[75 * 200 + 100] shr 16) and 0xFF
        assertEquals(0xCC, red)
        // no red halo: just outside the disc the background stays background-coloured
        val near = out.argb[75 * 200 + 100 + 52]
        assertTrue(((near shr 16) and 0xFF) < 0xB0, "red bled into the background: ${Integer.toHexString(near)}")
        assertEquals(p, applyBlur(p, BlurEdit(0), discSubject()))  // strength 0: nothing done
    }

    @Test fun strokesFixTheSubject() {
        val p = scene()
        // Keep sharp over the top-left corner; Blur over the disc's middle
        val edit = BlurEdit(BLUR_STRENGTH, listOf(
            BlurStroke(true, 0.08, listOf(0.05 to 0.07, 0.12 to 0.1)),
            BlurStroke(false, 0.05, listOf(0.5 to 0.5)),
        ))
        val out = applyBlur(p, edit, discSubject())
        assertTrue(channelSpread(out, 8, 8, 20, 16) > 80)  // kept sharp: still striped
        val m = blurMask(200, 150, discSubject(), edit.strokes)
        assertTrue(m[75 * 200 + 100] < 0.2f)  // the blurred spot
        assertTrue(m[60 * 200 + 100] > 0.9f)  // the rest of the disc still sharp
        assertTrue(m[10 * 200 + 15] > 0.9f)
    }

    @Test fun edgesSoftenWhereTheSubjectMeetsTheBlur() {
        fun border(edges: Int): Int {  // pixels along a line out of the disc between sharp and blurred
            val m = blurMask(200, 150, discSubject(), emptyList(), edges)
            return (100 until 200).count { m[75 * 200 + it] > 0.05f && m[75 * 200 + it] < 0.95f }
        }
        assertTrue(border(0) < border(BLUR_EDGES) && border(BLUR_EDGES) < border(100), "${border(0)} ${border(BLUR_EDGES)} ${border(100)}")
        val p = scene()
        val crisp = applyBlur(p, BlurEdit(BLUR_STRENGTH, edges = 0), discSubject())
        val soft = applyBlur(p, BlurEdit(BLUR_STRENGTH, edges = 100), discSubject())
        assertEquals(p.argb[75 * 200 + 100], soft.argb[75 * 200 + 100])  // the middle stays sharp
        assertTrue(!crisp.argb.contentEquals(soft.argb))
    }

    @Test fun aBigPhotoIsQuick() {
        val p = scene(4032, 3024)
        val t = System.nanoTime()
        applyBlur(p, BlurEdit(100), discSubject(4032, 3024))
        val seconds = (System.nanoTime() - t) / 1e9
        println("12 MP blur: %.2f s".format(seconds))
        assertTrue(seconds < 20)
    }

    @Test fun theModelFindsTheSubject() {
        val model = listOf(File("../app/src/main/assets/u2netp.onnx"), File("../../vendor/faces/u2netp.onnx")).firstOrNull { it.exists() }
        if (model == null) { println("u2netp.onnx not here: skipped"); return }
        SubjectFinder(model.readBytes()).use { finder ->
            val s = finder.find(scene(800, 600))
            assertTrue(s.at(0.5, 0.5) > 0.8f, "middle ${s.at(0.5, 0.5)}")
            assertTrue(s.at(0.05, 0.05) < 0.2f, "corner ${s.at(0.05, 0.05)}")
            File("build/subject-320.txt").writeText(s.values.joinToString(","))
        }
    }
}
