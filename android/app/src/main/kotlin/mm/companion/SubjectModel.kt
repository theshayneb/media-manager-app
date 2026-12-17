package mm.companion

import android.content.Context
import mm.core.SubjectFinder

/** Blur background's subject finder: u2netp.onnx in the app's assets (put there by the build), loaded once. */
object SubjectModel {
    private const val FILE = "u2netp.onnx"
    private var finder: SubjectFinder? = null

    @Synchronized fun finder(context: Context): SubjectFinder? {
        if (finder == null) finder = runCatching {
            context.assets.open(FILE).use { SubjectFinder(it.readBytes()) }
        }.getOrNull()
        return finder
    }
}
