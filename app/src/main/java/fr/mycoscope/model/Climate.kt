package fr.mycoscope.model

import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.exp
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min

/**
 * Normales climatiques SAFRAN-SIM2 2000-2025 (grille 0,1°, assets/climate.bin), températures
 * ramenées au niveau de la mer : T été, TN hiver, P annuelle, P automne, bilan hydrique d'été.
 * Identique à model.climate_at (pipeline).
 */
object Climate {
    const val NV = 5
    private const val ZMAX = 2.5
    @Volatile private var g: FloatArray? = null
    private var ny = 0
    private var nx = 0
    private var lat0 = 0.0
    private var lon0 = 0.0
    private var step = 0.1

    val loaded get() = g != null

    fun load(bytes: ByteArray) {
        val b = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
        require(bytes[0] == 'M'.code.toByte() && bytes[3] == 'L'.code.toByte()) { "climate.bin invalide" }
        b.position(4)
        b.int // version
        ny = b.int; nx = b.int
        lat0 = b.float.toDouble(); lon0 = b.float.toDouble(); step = b.float.toDouble()
        val nv = b.int
        require(nv == NV)
        val a = FloatArray(ny * nx * nv)
        b.asFloatBuffer().get(a)
        g = a
    }

    /** Variables au point (out de taille 5) ; false si la grille n'est pas chargée. */
    fun at(lat: Double, lon: Double, elev: Double, out: DoubleArray): Boolean {
        val a = g ?: return false
        val fy = (lat - lat0) / step
        val fx = (lon - lon0) / step
        val y0 = floor(fy).toInt().coerceIn(0, ny - 2)
        val x0 = floor(fx).toInt().coerceIn(0, nx - 2)
        val ty = (fy - y0).coerceIn(0.0, 1.0)
        val tx = (fx - x0).coerceIn(0.0, 1.0)
        val i00 = (y0 * nx + x0) * NV
        val i10 = ((y0 + 1) * nx + x0) * NV
        val i01 = (y0 * nx + x0 + 1) * NV
        val i11 = ((y0 + 1) * nx + x0 + 1) * NV
        for (k in 0 until NV) {
            out[k] = a[i00 + k] * (1 - ty) * (1 - tx) + a[i10 + k] * ty * (1 - tx) +
                a[i01 + k] * (1 - ty) * tx + a[i11 + k] * ty * tx
        }
        val e = if (elev.isNaN()) 0.0 else elev
        out[0] += Model.LAPSE * e
        out[1] += Model.LAPSE * e
        return true
    }

    /** Paramètres d'enveloppe climatique d'une espèce (bloc « climate » de species.json). */
    class Envelope(val mu: DoubleArray, val sd: DoubleArray, val lin: DoubleArray, val quad: DoubleArray,
                   val ref: Double, val alpha: Double, val floor: Double) {
        private val buf = ThreadLocal.withInitial { DoubleArray(NV) }

        fun factor(lat: Double, lon: Double, elev: Double): Double {
            val v = buf.get()!!
            if (!at(lat, lon, elev, v)) return 1.0
            var eta = 0.0
            for (k in 0 until NV) {
                val z = ((v[k] - mu[k]) / sd[k]).coerceIn(-ZMAX, ZMAX)
                eta += lin[k] * z + quad[k] * z * z
            }
            return max(floor, exp(min(0.0, alpha * (eta - ref))))
        }
    }
}
