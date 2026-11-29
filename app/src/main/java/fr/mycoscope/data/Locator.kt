package fr.mycoscope.data

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.location.Geocoder
import android.location.Location
import android.location.LocationManager
import androidx.core.content.ContextCompat
import androidx.core.location.LocationListenerCompat
import androidx.core.location.LocationManagerCompat
import androidx.core.location.LocationRequestCompat
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.util.Locale
import kotlin.coroutines.resume

object Locator {
    fun hasPermission(ctx: Context): Boolean =
        ContextCompat.checkSelfPermission(ctx, Manifest.permission.ACCESS_COARSE_LOCATION) ==
            PackageManager.PERMISSION_GRANTED ||
            ContextCompat.checkSelfPermission(ctx, Manifest.permission.ACCESS_FINE_LOCATION) ==
            PackageManager.PERMISSION_GRANTED

    fun hasFine(ctx: Context): Boolean =
        ContextCompat.checkSelfPermission(ctx, Manifest.permission.ACCESS_FINE_LOCATION) ==
            PackageManager.PERMISSION_GRANTED

    fun enabled(ctx: Context): Boolean =
        LocationManagerCompat.isLocationEnabled(ctx.getSystemService(Context.LOCATION_SERVICE) as LocationManager)

    @SuppressLint("MissingPermission")
    fun lastKnown(ctx: Context): Location? {
        val lm = ctx.getSystemService(Context.LOCATION_SERVICE) as LocationManager
        return lm.allProviders
            .mapNotNull { runCatching { lm.getLastKnownLocation(it) }.getOrNull() }
            .maxByOrNull { it.time }
    }

    /** Vrai si [b] doit remplacer [a] : plus récente de plus de 20 s, ou plus précise. */
    fun better(b: Location, a: Location?): Boolean {
        if (a == null) return true
        val dt = b.time - a.time
        if (dt > 20_000) return true
        if (dt < -20_000) return false
        val ab = if (b.hasAccuracy()) b.accuracy else 9_999f
        val aa = if (a.hasAccuracy()) a.accuracy else 9_999f
        return ab <= aa || (dt > 0 && ab <= aa * 1.5f)
    }

    /**
     * Suivi continu de la position : GPS (précis, en forêt sans réseau) et réseau (rapide en
     * ville), en gardant la meilleure mesure. Arrêté par [stop].
     */
    @SuppressLint("MissingPermission")
    fun start(ctx: Context, onFix: (Location) -> Unit): () -> Unit {
        val lm = ctx.getSystemService(Context.LOCATION_SERVICE) as LocationManager
        val exec = ContextCompat.getMainExecutor(ctx)
        val listeners = ArrayList<LocationListenerCompat>()
        var best: Location? = null
        for (prov in listOf(LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER)) {
            if (!lm.allProviders.contains(prov)) continue
            if (prov == LocationManager.GPS_PROVIDER && !hasFine(ctx)) continue
            val req = LocationRequestCompat.Builder(if (prov == LocationManager.GPS_PROVIDER) 2_000L else 10_000L)
                .setQuality(if (prov == LocationManager.GPS_PROVIDER) LocationRequestCompat.QUALITY_HIGH_ACCURACY
                            else LocationRequestCompat.QUALITY_BALANCED_POWER_ACCURACY)
                .setMinUpdateDistanceMeters(2f)
                .build()
            val l = LocationListenerCompat { loc ->
                if (better(loc, best)) { best = loc; onFix(loc) }
            }
            runCatching { LocationManagerCompat.requestLocationUpdates(lm, prov, req, exec, l) }
                .onSuccess { listeners += l }
        }
        return { for (l in listeners) runCatching { LocationManagerCompat.removeUpdates(lm, l) } }
    }

    /** Une seule mesure (pour les usages ponctuels) : dernière connue récente, sinon attente ≤ 20 s. */
    @SuppressLint("MissingPermission")
    suspend fun current(ctx: Context): Location? {
        val last = lastKnown(ctx)
        if (last != null && System.currentTimeMillis() - last.time < 2 * 60_000L) return last
        val fresh = withTimeoutOrNull(20_000L) {
            suspendCancellableCoroutine<Location?> { cont ->
                var stop: () -> Unit = {}
                stop = start(ctx) { loc ->
                    if (cont.isActive && (!loc.hasAccuracy() || loc.accuracy < 100f)) { stop(); cont.resume(loc) }
                }
                cont.invokeOnCancellation { stop() }
            }
        }
        return fresh ?: last
    }

    /** Best-effort place name from the phone's geocoder, else coordinates. */
    suspend fun name(ctx: Context, lat: Double, lon: Double): String = withContext(Dispatchers.IO) {
        runCatching {
            @Suppress("DEPRECATION")
            val a = Geocoder(ctx, Locale.getDefault()).getFromLocation(lat, lon, 1)?.firstOrNull()
            a?.locality ?: a?.subAdminArea ?: a?.adminArea
        }.getOrNull() ?: String.format(Locale.US, "%.3f, %.3f", lat, lon)
    }
}
