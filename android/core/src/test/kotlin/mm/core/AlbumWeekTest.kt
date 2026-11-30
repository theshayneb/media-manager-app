package mm.core

import java.time.LocalDate
import kotlin.test.Test
import kotlin.test.assertEquals

class AlbumWeekTest {
    @Test fun firstWeekJoinsTheNextWhenShort() {
        assertEquals(AlbumWeek(2026, 1, LocalDate.of(2026, 1, 1), LocalDate.of(2026, 1, 10)), albumWeek(LocalDate.of(2026, 1, 1)))
        assertEquals(1, albumWeek(LocalDate.of(2026, 1, 10)).number)
        assertEquals(AlbumWeek(2027, 1, LocalDate.of(2027, 1, 1), LocalDate.of(2027, 1, 9)), albumWeek(LocalDate.of(2027, 1, 5)))
    }

    @Test fun novemberWeeks() {
        assertEquals(AlbumWeek(2026, 46, LocalDate.of(2026, 11, 15), LocalDate.of(2026, 11, 21)), albumWeek(LocalDate.of(2026, 11, 21)))
        assertEquals(47, albumWeek(LocalDate.of(2026, 11, 22)).number)
    }

    @Test fun lastWeekEndsOnDecember31() {
        assertEquals(LocalDate.of(2026, 12, 31), albumWeek(LocalDate.of(2026, 12, 31)).last)
    }
}

class ApplyingTest {
    @Test fun keywordsAddAndRemove() {
        val f = XmpFields(keywords = listOf("Me", "josh"))
        assertEquals(listOf("josh", "queens"), f.applying(Change.Keywords(add = listOf("queens", "JOSH"), remove = listOf("me"))).keywords)
        assertEquals(5, f.applying(Change.Flag("Star", true)).rating)
        assertEquals(XmpFields(keywords = listOf("Me", "josh")), f.copy(label = "Red", bookmarked = true).applying(Change.ClearLabels))
    }
}

class ShadowsTest {
    /** The same numbers as photo_edit.py gives (the PC and the phone edit alike). */
    @Test fun sameAsThePc() {
        val at = intArrayOf(0, 10, 30, 46, 90, 128, 200, 255)
        fun table(sh: Int) = lookupTable(Adjustments(shadows = sh, contrast = 20, brightness = 10))[0].let { t -> at.map { t[it] } }
        assertEquals(listOf(0, 19, 79, 104, 122, 135, 221, 255), table(100))
        assertEquals(listOf(0, 0, 0, 6, 75, 134, 221, 255), table(-100))
        assertEquals(listOf(0, 0, 38, 61, 101, 135, 221, 255), table(40))
        val at2 = intArrayOf(0, 10, 30, 46, 90, 128, 200, 230, 255)
        fun high(h: Int) = lookupTable(Adjustments(highlights = h, contrast = 20, brightness = 10))[0].let { t -> at2.map { t[it] } }
        assertEquals(listOf(0, 0, 11, 32, 87, 137, 246, 255, 255), high(100))
        assertEquals(listOf(0, 0, 11, 32, 87, 127, 149, 199, 255), high(-100))
        val mid = lookupTable(Adjustments(shadows = 100))[0][128]
        kotlin.test.assertTrue(mid - 128 <= 4, "mid-grey moved to $mid")
    }
}

class LocationTest {
    private fun jpeg(): ByteArray {
        val img = java.awt.image.BufferedImage(20, 10, java.awt.image.BufferedImage.TYPE_INT_RGB)
        return java.io.ByteArrayOutputStream().also { javax.imageio.ImageIO.write(img, "jpg", it) }.toByteArray()
    }

    @Test fun cityStateCountryInXmpAndIptc() {
        var b = applyTags(jpeg(), Change.Keywords(add = listOf("queens")))
        b = applyTags(b, Change.Location("Queens", "New York", "United States"))
        val f = readFields(b)
        assertEquals(Triple("Queens", "New York", "United States"), Triple(f.city, f.state, f.country))
        assertEquals(listOf("queens"), f.keywords)  // the keywords are kept
        val j = Jpeg.parse(b)
        assertEquals("Queens", j.iptcText(IPTC_CITY))
        assertEquals("United States", j.iptcText(IPTC_COUNTRY))
        assertEquals(listOf("queens"), j.iptcKeywords)
        // only the city changed; then all emptied
        b = applyTags(b, Change.Location(city = "Brooklyn"))
        assertEquals(Triple("Brooklyn", "New York", "United States"), readFields(b).let { Triple(it.city, it.state, it.country) })
        b = applyTags(b, Change.Location("", "", ""))
        assertEquals(Triple("", "", ""), readFields(b).let { Triple(it.city, it.state, it.country) })
        assertEquals("", Jpeg.parse(b).iptcText(IPTC_CITY))
        assertEquals(XmpFields(city = "Rome"), XmpFields().applying(Change.Location(city = " Rome ")))
    }

    @Test fun pngGetsXmpOnly() {
        val img = java.awt.image.BufferedImage(8, 8, java.awt.image.BufferedImage.TYPE_INT_RGB)
        val png = java.io.ByteArrayOutputStream().also { javax.imageio.ImageIO.write(img, "png", it) }.toByteArray()
        assertEquals("Paris", readFields(applyTags(png, Change.Location(city = "Paris"))).city)
    }
}

class MissingDataTest {
    @Test fun whatIsMissing() {
        val re = renamePatternRegex("{MM}-{DD}-{YYYY} {hh}-{mm}-{ss} {AMPM}")
        assertEquals(emptyList(), missingData("11-21-2026 02-53-12 PM.jpg", XmpFields(keywords = listOf("q"), city = "queens"), re))
        assertEquals(emptyList(), missingData("11-21-2026 02-53-12 PM_1.jpg", XmpFields(keywords = listOf("q"), country = "usa"), re))
        assertEquals(listOf("Name not in your rename format"), missingData("PXL_20261121_195312.jpg", XmpFields(keywords = listOf("q"), state = "x"), re))
        assertEquals(listOf("Keywords: none", "Location: no City, State or Country"), missingData("11-21-2026 02-53-12 pm.jpg", XmpFields(), re))
    }
}
