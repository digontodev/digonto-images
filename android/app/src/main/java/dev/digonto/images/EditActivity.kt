package dev.digonto.images

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.os.Bundle
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.widget.FrameLayout
import android.widget.HorizontalScrollView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.SeekBar
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.FileProvider
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

/** the editor: a small copy is shown live, the full picture is made only when saving */
class EditActivity : AppCompatActivity() {

    private var preview: Bitmap? = null
    private var look = Look()
    private val undo = ArrayDeque<Look>()
    private lateinit var image: ImageView
    private lateinit var cropView: CropView
    private lateinit var tools: LinearLayout
    private lateinit var panel: LinearLayout
    private var tool = "Adjust"
    private var job: Job? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.BLACK) }
        val top = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(8), dp(8), dp(8), dp(8)) }
        top.addView(glassButton("✕") { finish() })
        top.addView(View(this), LinearLayout.LayoutParams(0, 1, 1f))
        top.addView(glassButton(tr("Undo")) { undo.removeLastOrNull()?.let { look = it; refresh() } })
        top.addView(glassButton(tr("Share")) { export(share = true) }.also { (it.layoutParams as? LinearLayout.LayoutParams)?.marginStart = dp(8) })
        top.addView(glassButton(tr("Save")) { export(share = false) }.also { (it.layoutParams as? LinearLayout.LayoutParams)?.marginStart = dp(8) })
        root.addView(top)

        val stage = FrameLayout(this)
        image = ImageView(this).apply { scaleType = ImageView.ScaleType.FIT_CENTER }
        stage.addView(image, FrameLayout.LayoutParams(MATCH, MATCH))
        cropView = CropView(this) { change(look.copy(crop = it), keepUndo = false) }
        cropView.visibility = View.GONE
        stage.addView(cropView, FrameLayout.LayoutParams(MATCH, MATCH))
        root.addView(stage, LinearLayout.LayoutParams(MATCH, 0, 1f))

        panel = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(16), dp(8), dp(16), dp(4)) }
        root.addView(panel)
        tools = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; setPadding(dp(8), dp(4), dp(8), dp(12)) }
        root.addView(tools)
        setContentView(root)
        drawTools()

        val uri = intent.data ?: run { finish(); return }
        lifecycleScope.launch {
            preview = withContext(Dispatchers.IO) { runCatching { Edit.load(this@EditActivity, uri, 1600) }.getOrNull() }
            if (preview == null) { Toast.makeText(this@EditActivity, tr("Could not open this picture"), Toast.LENGTH_LONG).show(); finish(); return@launch }
            refresh()
        }
    }

    private fun change(l: Look, keepUndo: Boolean = true) {
        if (keepUndo) undo.addLast(look)
        if (undo.size > 40) undo.removeFirst()
        look = l
        refresh()
    }

    /** redraw the preview off the main thread; in crop mode the uncropped picture is shown under the frame */
    private fun refresh() {
        val src = preview ?: return
        job?.cancel()
        val l = if (tool == "Crop") look.copy(crop = RectF(0f, 0f, 1f, 1f)) else look
        job = lifecycleScope.launch {
            val b = withContext(Dispatchers.Default) { Edit.apply(src, l) }
            image.setImageBitmap(b)
            if (tool == "Crop") cropView.show(b.width, b.height, look.crop)
        }
    }

    private fun drawTools() {
        tools.removeAllViews()
        for (t in listOf("Crop", "Turn", "Adjust", "Filters")) {
            tools.addView(TextView(this).apply {
                text = t; textSize = 14f; gravity = Gravity.CENTER
                setTextColor(if (t == tool) Dg.ROSE else Color.WHITE)
                setPadding(0, dp(10), 0, dp(10))
                setOnClickListener {
                    if (t == "Crop" && tool != "Crop") undo.addLast(look)
                    tool = t; drawTools(); refresh()
                }
            }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        }
        cropView.visibility = if (tool == "Crop") View.VISIBLE else View.GONE
        drawPanel()
    }

    private fun chipRow(items: List<Pair<String, () -> Unit>>, selected: String? = null): View {
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        for ((label, go) in items) row.addView(TextView(this).apply {
            text = label; textSize = 13f
            setTextColor(if (label == selected) Dg.DEEP else Color.WHITE)
            setPadding(dp(14), dp(8), dp(14), dp(8))
            background = android.graphics.drawable.GradientDrawable().apply {
                cornerRadius = dpf(16f)
                if (label == selected) setColor(Dg.ROSE) else { setColor(0x22FFFFFF); setStroke(dp(1), 0x44FFFFFF) }
            }
            setOnClickListener { go() }
        }, LinearLayout.LayoutParams(WRAP, WRAP).apply { marginEnd = dp(8) })
        return HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false; addView(row) }
    }

    private fun drawPanel() {
        panel.removeAllViews()
        when (tool) {
            "Crop" -> {
                fun ratio(r: Float?) = {
                    val w = image.drawable?.intrinsicWidth ?: 1; val h = image.drawable?.intrinsicHeight ?: 1
                    change(look.copy(crop = Edit.ratioBox(w, h, r)))
                }
                panel.addView(chipRow(listOf("Free" to ratio(null), "Square" to ratio(1f), "4:3" to ratio(4f / 3), "3:4" to ratio(3f / 4),
                    "16:9" to ratio(16f / 9), "9:16" to ratio(9f / 16))))
                panel.addView(hint("Drag the corners or move the frame."))
            }
            "Turn" -> panel.addView(chipRow(listOf(
                "↻ Right" to { change(look.copy(turns = (look.turns + 1) % 4, crop = RectF(0f, 0f, 1f, 1f))) },
                "↺ Left" to { change(look.copy(turns = (look.turns + 3) % 4, crop = RectF(0f, 0f, 1f, 1f))) },
                "⇋ Mirror" to { change(look.copy(flipH = !look.flipH, crop = RectF(0f, 0f, 1f, 1f))) },
            )))
            "Adjust" -> {
                slider(tr("Brightness"), look.bright) { look.copy(bright = it) }
                slider(tr("Contrast"), look.contrast) { look.copy(contrast = it) }
                slider(tr("Colour"), look.saturation) { look.copy(saturation = it) }
                slider(tr("Warmth"), look.warmth) { look.copy(warmth = it) }
            }
            "Filters" -> panel.addView(chipRow(Edit.FILTERS.map { f -> f to { change(look.copy(filter = f)); drawPanel() } }, look.filter))
        }
    }

    private fun hint(s: String) = TextView(this).apply { text = s; textSize = 12f; setTextColor(0x99FFFFFF.toInt()); setPadding(0, dp(6), 0, 0) }

    private fun slider(label: String, value: Float, make: (Float) -> Look) {
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        row.addView(TextView(this).apply { text = label; textSize = 13f; setTextColor(Color.WHITE) }, LinearLayout.LayoutParams(dp(90), WRAP))
        row.addView(SeekBar(this).apply {
            max = 200; progress = ((value + 1f) * 100).toInt()
            setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                var before: Look? = null
                override fun onStartTrackingTouch(s: SeekBar) { before = look }
                override fun onProgressChanged(s: SeekBar, p: Int, user: Boolean) { if (user) { look = make(p / 100f - 1f); refresh() } }
                override fun onStopTrackingTouch(s: SeekBar) { before?.let { undo.addLast(it) } }
            })
        }, LinearLayout.LayoutParams(0, WRAP, 1f))
        panel.addView(row)
    }

    private fun export(share: Boolean) {
        val uri = intent.data ?: return
        if (tool == "Crop") { tool = "Adjust"; drawTools() }
        if (share) { run(uri, png = false, share = true); return }
        AlertDialog.Builder(this).setTitle(tr("Save as"))
            .setItems(arrayOf("JPEG (smaller)", "PNG (best quality)")) { _, w -> run(uri, png = w == 1, share = false) }
            .show()
    }

    private fun run(uri: android.net.Uri, png: Boolean, share: Boolean) {
        val l = look
        Toast.makeText(this, tr("Working…"), Toast.LENGTH_SHORT).show()
        lifecycleScope.launch {
            val ok = withContext(Dispatchers.IO) {
                runCatching {
                    val full = Edit.load(this@EditActivity, uri, 6000) ?: return@runCatching null
                    val out = Edit.apply(full, l)
                    val name = "Digonto " + java.text.SimpleDateFormat("yyyy-MM-dd HH.mm.ss", java.util.Locale.ROOT).format(java.util.Date())
                    if (share) {
                        val dir = File(cacheDir, "share").apply { mkdirs(); listFiles()?.forEach { it.delete() } }
                        val f = File(dir, "$name.jpg")
                        f.outputStream().use { out.compress(Bitmap.CompressFormat.JPEG, 92, it) }
                        FileProvider.getUriForFile(this@EditActivity, "dev.digonto.images.files", f)
                    } else Edit.save(this@EditActivity, out, name, png)
                }.getOrNull()
            }
            when {
                ok == null -> Toast.makeText(this@EditActivity, tr("Could not save the picture"), Toast.LENGTH_LONG).show()
                share -> startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("image/jpeg")
                    .putExtra(Intent.EXTRA_STREAM, ok).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), "Share picture"))
                else -> Toast.makeText(this@EditActivity, tr("Saved in Pictures › Digonto Images"), Toast.LENGTH_LONG).show()
            }
        }
    }
}

/** the crop frame over the picture: drag a corner to resize, drag inside to move */
class CropView(ctx: Context, private val onChange: (RectF) -> Unit) : View(ctx) {
    private var picW = 1
    private var picH = 1
    private var box = RectF(0f, 0f, 1f, 1f)
    private val shade = Paint().apply { color = 0x99000000.toInt() }
    private val line = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE; style = Paint.Style.STROKE; strokeWidth = ctx.dpf(2f) }
    private val grid = Paint().apply { color = 0x66FFFFFF; strokeWidth = 1f }
    private val knob = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Dg.ROSE }
    private var grab = -1 // 0..3 corners, 4 move
    private var lastX = 0f
    private var lastY = 0f

    fun show(w: Int, h: Int, crop: RectF) { picW = w; picH = h; box = RectF(crop); invalidate() }

    /** where the picture sits in this view (FIT_CENTER) */
    private fun pic(): RectF {
        val s = minOf(width.toFloat() / picW, height.toFloat() / picH)
        val w = picW * s; val h = picH * s
        return RectF((width - w) / 2, (height - h) / 2, (width + w) / 2, (height + h) / 2)
    }

    private fun screen(): RectF { val p = pic(); return RectF(p.left + box.left * p.width(), p.top + box.top * p.height(), p.left + box.right * p.width(), p.top + box.bottom * p.height()) }

    override fun onDraw(c: Canvas) {
        val p = pic(); val r = screen()
        c.drawRect(p.left, p.top, p.right, r.top, shade); c.drawRect(p.left, r.bottom, p.right, p.bottom, shade)
        c.drawRect(p.left, r.top, r.left, r.bottom, shade); c.drawRect(r.right, r.top, p.right, r.bottom, shade)
        for (i in 1..2) {
            c.drawLine(r.left + r.width() * i / 3, r.top, r.left + r.width() * i / 3, r.bottom, grid)
            c.drawLine(r.left, r.top + r.height() * i / 3, r.right, r.top + r.height() * i / 3, grid)
        }
        c.drawRect(r, line)
        val k = context.dpf(7f)
        for ((x, y) in listOf(r.left to r.top, r.right to r.top, r.left to r.bottom, r.right to r.bottom)) c.drawCircle(x, y, k, knob)
    }

    override fun onTouchEvent(e: MotionEvent): Boolean {
        val r = screen(); val p = pic()
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                val near = context.dpf(32f)
                val corners = listOf(r.left to r.top, r.right to r.top, r.left to r.bottom, r.right to r.bottom)
                grab = corners.indexOfFirst { (x, y) -> Math.hypot((x - e.x).toDouble(), (y - e.y).toDouble()) < near }
                if (grab < 0 && r.contains(e.x, e.y)) grab = 4
                lastX = e.x; lastY = e.y
                parent?.requestDisallowInterceptTouchEvent(true)
                return grab >= 0
            }
            MotionEvent.ACTION_MOVE -> {
                if (grab < 0) return false
                val dx = (e.x - lastX) / p.width(); val dy = (e.y - lastY) / p.height()
                lastX = e.x; lastY = e.y
                val min = 0.05f
                val b = RectF(box)
                when (grab) {
                    0 -> { b.left = (b.left + dx).coerceIn(0f, b.right - min); b.top = (b.top + dy).coerceIn(0f, b.bottom - min) }
                    1 -> { b.right = (b.right + dx).coerceIn(b.left + min, 1f); b.top = (b.top + dy).coerceIn(0f, b.bottom - min) }
                    2 -> { b.left = (b.left + dx).coerceIn(0f, b.right - min); b.bottom = (b.bottom + dy).coerceIn(b.top + min, 1f) }
                    3 -> { b.right = (b.right + dx).coerceIn(b.left + min, 1f); b.bottom = (b.bottom + dy).coerceIn(b.top + min, 1f) }
                    4 -> {
                        val mx = dx.coerceIn(-b.left, 1f - b.right); val my = dy.coerceIn(-b.top, 1f - b.bottom)
                        b.offset(mx, my)
                    }
                }
                box = b; invalidate()
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> { if (grab >= 0) onChange(RectF(box)); grab = -1 }
        }
        return true
    }
}
