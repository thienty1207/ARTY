package app.arty.posespike

import java.nio.ByteBuffer

/*
 * Small MP4 files whose tables say whatever a test wants. The samples are five bytes that every chunk
 * shares, so a few kilobytes can declare millions of them; the file can be listed but not decoded.
 */

/** H.264 baseline parameter sets, written by hand and read back with FFmpeg's `trace_headers`. */
private val SPS_320_X_240 = bytesOf("6742c01eda0507e4")
val SPS_16384_X_16384 = bytesOf("6742c01eda001000008019")
private val PPS = bytesOf("68ce3880")

private val SAMPLE = bytesOf("0000000165") // the length of a NAL unit and its one byte
private const val SAMPLES_PER_CHUNK = 100

/** A video track of [samples] frames, each 1 / [timescale] s long. */
fun madeVideo(
    samples: Int = 30,
    timescale: Int = 30,
    width: Int = 320,
    height: Int = 240,
    sps: ByteArray = SPS_320_X_240,
): ByteArray {
    val avcC = box(
        "avcC", byteArrayOf(1) + sps.copyOfRange(1, 4) + bytesOf("ffe1"), shorts(sps.size), sps,
        byteArrayOf(1), shorts(PPS.size), PPS,
    )
    val entry = box(
        "avc1", ByteArray(6) + shorts(1), ByteArray(16), shorts(width, height),
        ints(0x480000, 0x480000, 0), shorts(1), ByteArray(32), shorts(24, 0xffff), avcC,
    )
    return movie("vide", entry, samples, timescale, width, height)
}

/** The same with an AMR sound track, which needs no codec data, and no video track. */
fun madeSound(): ByteArray {
    val entry = box("samr", ByteArray(6) + shorts(1), ByteArray(8), shorts(1, 16, 0, 0), ints(8000 shl 16))
    return movie("soun", entry, samples = 50, timescale = 50, width = 0, height = 0)
}

private fun movie(
    handler: String,
    entry: ByteArray,
    samples: Int,
    timescale: Int,
    width: Int,
    height: Int,
): ByteArray {
    val matrix = ints(0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)
    val chunks = (samples + SAMPLES_PER_CHUNK - 1) / SAMPLES_PER_CHUNK
    val ftyp = box("ftyp", "isom".toByteArray(), ints(512), "isom".toByteArray())
    val mdat = box("mdat", ByteArray(SAMPLE.size * SAMPLES_PER_CHUNK) { SAMPLE[it % SAMPLE.size] })
    val table = box(
        "stbl",
        box("stsd", ints(0, 1), entry),
        box("stts", ints(0, 1, samples, 1)),
        box("stsc", ints(0, 1, 1, SAMPLES_PER_CHUNK, 1)),
        box("stsz", ints(0, SAMPLE.size, samples)), // one size for all
        box("stco", ints(0, chunks), ints(*IntArray(chunks) { ftyp.size + 8 })),
    )
    val media = box(
        "mdia",
        box("mdhd", ints(0, 0, 0, timescale, samples, 0x55c40000)),
        box("hdlr", ints(0, 0), handler.toByteArray(), ByteArray(13)),
        box(
            "minf",
            if (handler == "vide") box("vmhd", ints(1, 0, 0)) else box("smhd", ints(0, 0)),
            box("dinf", box("dref", ints(0, 1), box("url ", ints(1)))),
            table,
        ),
    )
    val header = box("mvhd", ints(0, 0, 0, timescale, samples, 0x10000, 0x1000000, 0, 0), matrix, ByteArray(24), ints(2))
    val track = box(
        "tkhd", ints(7, 0, 0, 1, 0, samples, 0, 0, 0, 0), matrix, ints(width shl 16, height shl 16),
    )
    return ftyp + mdat + box("moov", header, box("trak", track, media))
}

private fun box(type: String, vararg parts: ByteArray): ByteArray {
    val size = 8 + parts.sumOf { it.size }
    val bytes = ByteBuffer.allocate(size).putInt(size).put(type.toByteArray())
    parts.forEach { bytes.put(it) }
    return bytes.array()
}

private fun ints(vararg values: Int): ByteArray =
    ByteBuffer.allocate(4 * values.size).apply { values.forEach { putInt(it) } }.array()

private fun shorts(vararg values: Int): ByteArray =
    ByteBuffer.allocate(2 * values.size).apply { values.forEach { putShort(it.toShort()) } }.array()

private fun bytesOf(hex: String): ByteArray = hex.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
