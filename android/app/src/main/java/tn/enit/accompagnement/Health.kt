package tn.enit.accompagnement

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringArrayResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject
import java.time.LocalDate

private const val SECRET = "Prefer not to say"
private val cancerTypes = listOf("Breast", "Cervical", "Other", SECRET)
private val carePhases = listOf("PROVISOIRE") + listOf("Diagnosis", "Active treatment", "Post-treatment",
    "Follow-up", "Remission", "Recurrence", "Palliative care").map { "$it (PROVISOIRE)" }
private val periods = listOf("<1 yr", "1–2 yrs", "3–5 yrs", ">5 yrs", SECRET)
private val facilities = listOf("Public hospital", "Private clinic", "Abroad", SECRET)
private val treatmentValues = listOf("Surgery", "Reconstruction", "Chemotherapy", "Radiotherapy",
    "Hormone therapy", "Targeted therapy", "Immunotherapy", SECRET)
private val effectValues = listOf("Fatigue", "Pain", "Nausea", "Vomiting", "Appetite loss", "Insomnia",
    "Hot flashes", "Hair loss", "Lymphedema", "Neuropathy", "Mood changes").map { "$it (PROVISOIRE)" }

private data class Checkin(val date: String, val effects: List<String>)

/** True only when the latest health consent is "Given". The server checks it again on every request. */
@Composable
fun healthAllowed(): Boolean {
    val api = stringResource(R.string.api_url)
    var allowed by remember { mutableStateOf(false) }
    LaunchedEffect(Session.token) {
        allowed = try {
            val list = JSONArray(send("GET", api, "/api/v1/consents", null, Session.token))
            (0 until list.length()).map { list.getJSONObject(it) }
                .lastOrNull { it.getString("consent_purpose") == "Health data" }
                ?.getString("consent_status") == "Given"
        } catch (e: Exception) {
            false
        }
    }
    return allowed
}

private fun strings(array: JSONArray) = (0 until array.length()).map { array.getString(it) }

private fun errorMessage(e: Exception) = when {
    e !is ApiError -> R.string.error_network
    e.status == 401 -> R.string.error_session
    e.status == 403 -> R.string.error_health_consent
    e.status == 422 -> R.string.error_input
    else -> R.string.error_server
}

@Composable
private fun CheckList(values: List<String>, labels: Array<String>, selected: Set<String>, onChange: (Set<String>) -> Unit) {
    values.forEachIndexed { i, value ->
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Checkbox(value in selected, { checked ->
                onChange(
                    when {
                        !checked -> selected - value
                        value == SECRET -> setOf(SECRET)
                        else -> selected - SECRET + value
                    }
                )
            })
            Text(labels[i])
        }
    }
}

@Composable
fun Health(onFertility: () -> Unit) {
    var tab by remember { mutableIntStateOf(0) }
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(stringResource(R.string.health_space), style = MaterialTheme.typography.titleLarge)
        TabRow(tab) {
            Tab(tab == 0, { tab = 0 }, text = { Text(stringResource(R.string.my_journey)) })
            Tab(tab == 1, { tab = 1 }, text = { Text(stringResource(R.string.checkins)) })
        }
        if (tab == 0) Journey(onFertility) else Checkins()
    }
}

@Composable
private fun Journey(onFertility: () -> Unit) {
    val api = stringResource(R.string.api_url)
    val scope = rememberCoroutineScope()
    var cancer by remember { mutableStateOf(SECRET) }
    var phase by remember { mutableStateOf("PROVISOIRE") }
    var period by remember { mutableStateOf(SECRET) }
    var facility by remember { mutableStateOf(SECRET) }
    var year by remember { mutableStateOf("") }
    var treatments by remember { mutableStateOf(setOf<String>()) }
    var fertility by remember { mutableStateOf(false) }
    var loading by remember { mutableStateOf(true) }
    var message by remember { mutableStateOf<Int?>(null) }

    LaunchedEffect(Unit) {
        try {
            val p = JSONObject(send("GET", api, "/api/v1/health/profile", null, Session.token))
            cancer = p.getString("cancer_type")
            phase = p.getString("care_phase")
            period = p.getString("diagnosis_period_band")
            facility = p.getString("facility_type")
            year = if (p.isNull("diagnosis_year")) "" else p.getInt("diagnosis_year").toString()
            treatments = strings(p.getJSONArray("treatment_types")).toSet()
            fertility = !p.isNull("fertility_info_interest") && p.getBoolean("fertility_info_interest")
            loading = false
        } catch (e: Exception) {
            // 404 means that nothing has been saved yet.
            if (e is ApiError && e.status == 404) loading = false else message = errorMessage(e)
        }
    }

    if (loading) {
        message?.let { Text(stringResource(it)) } ?: LinearProgressIndicator(Modifier.fillMaxWidth())
        return
    }
    Choice(R.string.cancer_type, cancerTypes.zip(stringArrayResource(R.array.cancer_types)), cancer) { cancer = it }
    Choice(R.string.care_phase, carePhases.zip(stringArrayResource(R.array.care_phases)), phase) { phase = it }
    Choice(R.string.diagnosis_period, periods.zip(stringArrayResource(R.array.periods)), period) { period = it }
    OutlinedTextField(year, { year = it.filter(Char::isDigit).take(4) }, Modifier.fillMaxWidth(), singleLine = true,
        label = { Text(stringResource(R.string.diagnosis_year)) },
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number))
    Choice(R.string.facility, facilities.zip(stringArrayResource(R.array.facilities)), facility) { facility = it }
    Text(stringResource(R.string.treatments), style = MaterialTheme.typography.titleMedium)
    CheckList(treatmentValues, stringArrayResource(R.array.treatment_names), treatments) { treatments = it }
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Checkbox(fertility, { fertility = it })
        Text(stringResource(R.string.fertility_interest))
    }
    Button({
        message = null
        val number = year.toIntOrNull()
        if (year.isNotEmpty() && (number == null || number !in 1950..LocalDate.now().year)) {
            message = R.string.error_input
        } else {
            scope.launch {
                message = try {
                    send("PUT", api, "/api/v1/health/profile", JSONObject()
                        .put("cancer_type", cancer).put("care_phase", phase)
                        .put("diagnosis_period_band", period).put("facility_type", facility)
                        .put("diagnosis_year", number ?: JSONObject.NULL)
                        .put("treatment_types", JSONArray(treatments.toList()))
                        .put("fertility_info_interest", fertility), Session.token)
                    R.string.saved
                } catch (e: Exception) {
                    errorMessage(e)
                }
            }
        }
    }, Modifier.fillMaxWidth().heightIn(min = 52.dp)) { Text(stringResource(R.string.save)) }
    message?.let { Text(stringResource(it)) }
    if (fertility) OutlinedButton(onFertility, Modifier.fillMaxWidth()) { Text(stringResource(R.string.fertility_fiches)) }
}

@Composable
private fun Checkins() {
    val api = stringResource(R.string.api_url)
    val scope = rememberCoroutineScope()
    val names = stringArrayResource(R.array.effect_names)
    var selected by remember { mutableStateOf(setOf<String>()) }
    var history by remember { mutableStateOf<List<Checkin>>(emptyList()) }
    var message by remember { mutableStateOf<Int?>(null) }
    var busy by remember { mutableStateOf(false) }
    var reload by remember { mutableIntStateOf(0) }

    LaunchedEffect(reload) {
        try {
            val list = JSONArray(send("GET", api, "/api/v1/health/checkins", null, Session.token))
            history = (0 until list.length()).map { list.getJSONObject(it) }
                .map { Checkin(it.getString("checkin_date"), strings(it.getJSONArray("side_effects"))) }
        } catch (e: Exception) {
            message = errorMessage(e)
        }
    }

    Text(stringResource(R.string.today_effects, LocalDate.now().toString()), style = MaterialTheme.typography.titleMedium)
    CheckList(effectValues, names, selected) { selected = it }
    Button({
        busy = true
        message = null
        scope.launch {
            message = try {
                post(api, "/api/v1/health/checkins", JSONObject()
                    .put("checkin_date", LocalDate.now().toString())
                    .put("side_effects", JSONArray(selected.toList())), Session.token)
                selected = emptySet()
                reload++
                R.string.saved
            } catch (e: Exception) {
                errorMessage(e)
            }
            busy = false
        }
    }, Modifier.fillMaxWidth().heightIn(min = 52.dp), enabled = !busy) { Text(stringResource(R.string.save_checkin)) }
    message?.let { Text(stringResource(it)) }

    if (history.isNotEmpty()) {
        Text(stringResource(R.string.chart_title), style = MaterialTheme.typography.titleMedium)
        history.take(7).reversed().forEach { checkin ->
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(checkin.date, Modifier.width(110.dp))
                Box(Modifier.width((checkin.effects.size * 16).dp).height(16.dp).background(MaterialTheme.colorScheme.primary))
                Text("  " + checkin.effects.size)
            }
        }
        Text(stringResource(R.string.history), style = MaterialTheme.typography.titleMedium)
        history.forEach { checkin ->
            val labels = checkin.effects.map { names.getOrElse(effectValues.indexOf(it)) { _ -> it } }
            Text(checkin.date + " : " + labels.joinToString().ifEmpty { stringResource(R.string.no_effect) })
        }
    }
}
