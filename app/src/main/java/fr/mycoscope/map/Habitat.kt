package fr.mycoscope.map

import fr.mycoscope.model.Enc
import fr.mycoscope.model.Species

/**
 * Habitat lissé : moyenne sur une fenêtre (2r+1)² des pixels valides (≈ 190 m à z12).
 * Tient compte des lisières et de l'imprécision des contours (BD Forêt, géologie au 1/50 000) ;
 * améliore l'accord avec les observations précises (VC, calage 2026-11). Identique à
 * model.smooth_habitat (pipeline).
 */
object Habitat {
    /** nb : 9 tuiles (ligne par ligne, centre = 4), null si absentes. */
    fun smoothed(px: IntArray, nb: Array<IntArray?>?, sp: Species, r: Int): DoubleArray {
        if (r == 0 || nb == null) return DoubleArray(256 * 256) { sp.habitatPixel(px[it]) }
        val p = 256 + 2 * r
        // images intégrales (somme de H et nombre de pixels valides)
        val sh = DoubleArray((p + 1) * (p + 1))
        val sv = IntArray((p + 1) * (p + 1))
        for (jj in 0 until p) {
            var rowH = 0.0
            var rowV = 0
            for (ii in 0 until p) {
                val c = pixel(nb, ii - r, jj - r)
                if (c != 0 && Enc.valid(c)) { rowH += sp.habitatPixel(c); rowV++ }
                val k = (jj + 1) * (p + 1) + ii + 1
                sh[k] = sh[k - (p + 1)] + rowH
                sv[k] = sv[k - (p + 1)] + rowV
            }
        }
        val w = 2 * r + 1
        val out = DoubleArray(256 * 256)
        for (j in 0 until 256) for (i in 0 until 256) {
            val a = j * (p + 1) + i
            val b = j * (p + 1) + i + w
            val c = (j + w) * (p + 1) + i
            val d = (j + w) * (p + 1) + i + w
            val n = sv[d] - sv[b] - sv[c] + sv[a]
            out[j * 256 + i] = if (n > 0) (sh[d] - sh[b] - sh[c] + sh[a]) / n else 0.0
        }
        return out
    }

    fun smoothedAt(nb: Array<IntArray?>, sp: Species, r: Int, i: Int, j: Int): Double {
        var s = 0.0
        var n = 0
        for (dj in -r..r) for (di in -r..r) {
            val c = pixel(nb, i + di, j + dj)
            if (c != 0 && Enc.valid(c)) { s += sp.habitatPixel(c); n++ }
        }
        return if (n > 0) s / n else 0.0
    }

    /** Pixel (i, j) relatif à la tuile centrale, pouvant déborder sur les voisines. */
    private fun pixel(nb: Array<IntArray?>, i: Int, j: Int): Int {
        val tx = if (i < 0) 0 else if (i > 255) 2 else 1
        val ty = if (j < 0) 0 else if (j > 255) 2 else 1
        val t = nb[ty * 3 + tx] ?: return 0
        return t[((j + 256) % 256) * 256 + (i + 256) % 256]
    }
}
