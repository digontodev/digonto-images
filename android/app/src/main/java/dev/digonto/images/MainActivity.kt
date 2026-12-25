package dev.digonto.images

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity

/** start: choose a picture (or share one to Digonto Images from any app) */
class MainActivity : AppCompatActivity() {

    private val pick = registerForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri -> uri?.let(::edit) }
    private val camera = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> uri?.let(::edit) }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Dg.PAPER) }
        root.addView(header(tr("Digonto Images"), "Crop, turn, adjust and filters - on your phone", null))
        val body = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(20), dp(28), dp(20), dp(20)); gravity = Gravity.CENTER_HORIZONTAL }
        body.addView(TextView(this).apply {
            text = tr("Pick a picture to edit.\nThe original is never changed: the result is saved as a new picture in Pictures › Digonto Images.")
            textSize = 15f; setTextColor(Dg.INK); setLineSpacing(0f, 1.2f)
        })
        body.addView(mainButton(tr("Choose from gallery")) {
            pick.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
        }.lp(MATCH, WRAP, margin = dp(6)).also { (it.layoutParams as LinearLayout.LayoutParams).topMargin = dp(24) })
        body.addView(plainButton(tr("Open a file…")) { camera.launch(arrayOf("image/*")) }.lp(MATCH, WRAP, margin = dp(6)))
        body.addView(TextView(this).apply {
            text = tr("Tip: in Gallery or Files, use Share › Digonto Images.")
            textSize = 13f; setTextColor(Dg.SOFT); setPadding(0, dp(18), 0, 0)
        })
        root.addView(body)
        setContentView(root)
        if (savedInstanceState == null) Splash.show(this, tr("Digonto Images"))
        handle(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handle(intent)
    }

    private fun handle(i: Intent?) {
        i ?: return
        val uri: Uri? = when (i.action) {
            Intent.ACTION_SEND -> if (Build.VERSION.SDK_INT >= 33) i.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
                                  else @Suppress("DEPRECATION") i.getParcelableExtra(Intent.EXTRA_STREAM)
            Intent.ACTION_EDIT, Intent.ACTION_VIEW -> i.data
            else -> null
        }
        i.action = null
        uri?.let(::edit)
    }

    private fun edit(uri: Uri) {
        startActivity(Intent(this, EditActivity::class.java).setData(uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
    }
}
