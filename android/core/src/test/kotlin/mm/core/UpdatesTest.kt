package mm.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

class UpdatesTest {
    @Test fun versionsCompareAsNumbers() {
        assertTrue(isNewer("0.1.46", "0.1.45"))
        assertTrue(isNewer("0.1.100", "0.1.99"))
        assertTrue(isNewer("0.2", "0.1.45"))
        assertFalse(isNewer("0.1.45", "0.1.45"))
        assertFalse(isNewer("0.1.44", "0.1.45"))
    }

    @Test fun picksTheNewestPhoneReleaseOnly() {
        val list = listOf(
            "0.9.0" to "https://x/0.9.0/MediaManager-windows.zip",  // the PC's: not for the phone
            "android-0.1.46" to "https://x/46.apk",
            "android-0.1.47" to "https://x/47.apk",
            "android-0.1.48" to null,  // no APK (yet)
            "android-0.1.40" to "https://x/40.apk",
        )
        assertEquals(AppRelease("0.1.47", "https://x/47.apk"), newestPhoneRelease(list, "0.1.45"))
        assertNull(newestPhoneRelease(list, "0.1.47"))
        assertNull(newestPhoneRelease(emptyList(), "0.1.45"))
    }
}
