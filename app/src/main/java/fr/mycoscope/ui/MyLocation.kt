package fr.mycoscope.ui

import android.Manifest
import android.content.Intent
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import fr.mycoscope.data.Locator
import fr.mycoscope.map.LocationDotOverlay
import org.osmdroid.util.GeoPoint
import org.osmdroid.views.MapView
import kotlin.math.max

/** État de la localisation, affiché sous la carte. */
class LocState {
    var message by mutableStateOf<String?>(null)
    var accuracy by mutableStateOf<Float?>(null)
}

/**
 * Suit la position du téléphone (GPS + réseau) tant que l'application est au premier plan,
 * dessine le point bleu, et centre la carte à la première mesure puis à chaque appui sur ◎.
 * Retourne l'action du bouton.
 */
@Composable
fun rememberMyLocation(mapView: MapView, dot: LocationDotOverlay, zoom: Double, state: LocState): () -> Unit {
    val ctx = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    var granted by remember { mutableIntStateOf(if (Locator.hasPermission(ctx)) 1 else 0) }
    var centerNext by remember { mutableStateOf(true) }

    fun show(lat: Double, lon: Double, acc: Float?, center: Boolean) {
        val p = GeoPoint(lat, lon)
        dot.point = p
        dot.accuracyM = acc ?: 0f
        state.accuracy = acc
        if (center) mapView.controller.animateTo(p, max(mapView.zoomLevelDouble, zoom), 700L)
        mapView.invalidate()
    }

    fun diagnose() {
        state.message = when {
            !Locator.hasPermission(ctx) -> "Localisation refusée : autorisez-la dans les réglages d'Android."
            !Locator.enabled(ctx) -> "Localisation du téléphone désactivée : activez-la (menu rapide)."
            !Locator.hasFine(ctx) -> "Position approximative seulement : autorisez la « position exacte »."
            dot.point == null -> "Recherche du GPS… (plus rapide à découvert)"
            else -> null
        }
    }

    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        granted = if (Locator.hasPermission(ctx)) granted + 1 else 0
        diagnose()
    }
    val perms = arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)

    LaunchedEffect(Unit) { if (!Locator.hasPermission(ctx)) launcher.launch(perms) }

    // suivi continu, seulement au premier plan (batterie)
    DisposableEffect(lifecycle, granted) {
        var stop: () -> Unit = {}
        fun startTracking() {
            stop()
            if (!Locator.hasPermission(ctx)) { diagnose(); return }
            Locator.lastKnown(ctx)?.takeIf { System.currentTimeMillis() - it.time < 10 * 60_000L }?.let {
                if (dot.point == null) show(it.latitude, it.longitude, if (it.hasAccuracy()) it.accuracy else null, centerNext)
            }
            stop = Locator.start(ctx) { loc ->
                show(loc.latitude, loc.longitude, if (loc.hasAccuracy()) loc.accuracy else null, centerNext)
                centerNext = false
                diagnose()
            }
            diagnose()
        }
        val obs = LifecycleEventObserver { _, e ->
            when (e) {
                Lifecycle.Event.ON_RESUME -> startTracking()
                Lifecycle.Event.ON_PAUSE -> { stop(); stop = {} }
                else -> {}
            }
        }
        lifecycle.addObserver(obs)
        onDispose { lifecycle.removeObserver(obs); stop() }
    }

    return action@{
        when {
            !Locator.hasPermission(ctx) -> launcher.launch(perms)
            !Locator.enabled(ctx) -> runCatching {
                ctx.startActivity(Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            }
            else -> {
                val p = dot.point
                if (p != null) mapView.controller.animateTo(p, max(mapView.zoomLevelDouble, zoom), 700L)
                else centerNext = true
                diagnose()
            }
        }
    }
}
