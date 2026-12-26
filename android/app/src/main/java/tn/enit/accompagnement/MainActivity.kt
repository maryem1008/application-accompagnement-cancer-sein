package tn.enit.accompagnement

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp

private val Colors = lightColorScheme(
    primary = Color(0xFFA54875), onPrimary = Color.White,
    background = Color(0xFFFFF7FA), onBackground = Color(0xFF3D2A33),
    surface = Color.White, onSurface = Color(0xFF3D2A33),
    error = Color(0xFFB3261E),
)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { MaterialTheme(colorScheme = Colors) { App() } }
    }
}

private enum class Step { WELCOME, AGE, BLOCKED, NEXT }

@Composable
private fun App() {
    var step by rememberSaveable { mutableStateOf(Step.WELCOME) }
    val gradient = Brush.verticalGradient(listOf(Color(0xFFFFF1F7), Color(0xFFE9E0FF)))
    Surface(Modifier.fillMaxSize()) {
        Column(
            Modifier.fillMaxSize().background(gradient).safeDrawingPadding()
                .verticalScroll(rememberScrollState()).padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterVertically),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            when (step) {
                Step.WELCOME -> {
                    Message(R.string.welcome)
                    Message(R.string.limits)
                    Action(R.string.start) { step = Step.AGE }
                }
                Step.AGE -> {
                    Message(R.string.age_question)
                    Action(R.string.yes) { step = Step.NEXT }
                    Action(R.string.no) { step = Step.BLOCKED }
                }
                Step.BLOCKED -> {
                    Message(R.string.blocked)
                    Action(R.string.back) { step = Step.WELCOME }
                }
                Step.NEXT -> {
                    Message(R.string.next_step)
                    Action(R.string.back) { step = Step.WELCOME }
                }
            }
        }
    }
}

@Composable
private fun Message(id: Int) =
    Text(stringResource(id), style = MaterialTheme.typography.titleLarge, textAlign = TextAlign.Center)

@Composable
private fun Action(id: Int, onClick: () -> Unit) =
    Button(onClick, Modifier.fillMaxWidth().heightIn(min = 52.dp)) { Text(stringResource(id)) }
