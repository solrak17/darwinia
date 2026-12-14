"""
Parches de realismo para el repo 0xSanei/darwinia.

Uso (dentro de tu clon o Codespace de darwinia):
    python darwinia_patch.py /ruta/a/darwinia          # aplica
    python darwinia_patch.py /ruta/a/darwinia --check  # solo comprueba si se puede aplicar

Qué cambia:
  core/agent.py
    1. Comisiones: cada operación paga DARWINIA_FEE por lado (0.1 % por defecto, como Binance spot).
    2. Solo compras (DARWINIA_LONG_ONLY=1 por defecto): una señal SELL cierra el largo, no abre un corto.
    3. Stops realistas: stop-loss y take-profit se revisan con el máximo y el mínimo de la vela, no solo
       con el cierre. Si en la misma vela se tocan los dos, se asume el stop (pesimista). Si la vela abre
       por debajo del stop, sale a la apertura.
  evolution/fitness.py
    4. Penaliza a los agentes con pocas operaciones (< DARWINIA_MIN_TRADES, 10 por defecto): dos o tres
       trades afortunados ya no bastan para ser campeón.

Cada archivo se guarda antes como <archivo>.orig. Si el código de Darwinia cambió y algún fragmento ya no
coincide, el script no toca nada y te dice cuál falló. Volver a correrlo sobre archivos ya parcheados no hace nada.
"""
from __future__ import annotations

import sys
from pathlib import Path

MARK = "# arena-patch"

AGENT_PATCHES = [
    (  # constantes configurables
        "from .types import TradeAction, Signal, Position, TradeResult\n",
        "from .types import TradeAction, Signal, Position, TradeResult\n"
        "import os  # arena-patch\n\n"
        "FEE_RATE = float(os.getenv('DARWINIA_FEE', '0.001'))  # arena-patch: comisión por lado\n"
        "LONG_ONLY = os.getenv('DARWINIA_LONG_ONLY', '1') == '1'  # arena-patch: spot, sin cortos\n",
    ),
    (  # solo compras
        "                if self.state.position is None:\n"
        "                    self._open_position(candles[i], 'short')\n",
        "                if self.state.position is None and not LONG_ONLY:  # arena-patch\n"
        "                    self._open_position(candles[i], 'short')\n",
    ),
    (  # precio de salida explícito
        "    def _close_position(self, candle: np.ndarray):\n"
        "        \"\"\"Close current position and record result.\"\"\"\n"
        "        if self.state.position is None:\n"
        "            return\n"
        "\n"
        "        price = candle[4]\n",
        "    def _close_position(self, candle: np.ndarray, price: float = None):\n"
        "        \"\"\"Close current position and record result.\"\"\"\n"
        "        if self.state.position is None:\n"
        "            return\n"
        "\n"
        "        price = candle[4] if price is None else price  # arena-patch: precio de salida explícito\n",
    ),
    (  # comisiones
        "            pnl = (pos.entry_price - price) * pos.size\n"
        "            pnl_pct = (pos.entry_price - price) / pos.entry_price\n"
        "\n"
        "        self.state.cash += pos.size * pos.entry_price + pnl\n",
        "            pnl = (pos.entry_price - price) * pos.size\n"
        "            pnl_pct = (pos.entry_price - price) / pos.entry_price\n"
        "\n"
        "        fees = (pos.entry_price + price) * pos.size * FEE_RATE  # arena-patch: entrada + salida\n"
        "        pnl -= fees\n"
        "        pnl_pct -= 2 * FEE_RATE\n"
        "\n"
        "        self.state.cash += pos.size * pos.entry_price + pnl\n",
    ),
    (  # stops con máximo/mínimo de la vela
        "        pos = self.state.position\n"
        "        current_price = candle[4]\n"
        "\n"
        "        if pos.direction == 'long':\n"
        "            pnl_pct = (current_price - pos.entry_price) / pos.entry_price\n"
        "        else:\n"
        "            pnl_pct = (pos.entry_price - current_price) / pos.entry_price\n"
        "\n"
        "        sl = self.dna.stop_loss_pct * 0.2 + 0.01  # [1%, 21%]\n"
        "        tp = self.dna.take_profit_pct * 0.5 + 0.01  # [1%, 51%]\n"
        "\n"
        "        if pnl_pct <= -sl:\n"
        "            self._close_position(candle)\n"
        "        elif pnl_pct >= tp:\n"
        "            self._close_position(candle)\n",
        "        pos = self.state.position\n"
        "        sl = self.dna.stop_loss_pct * 0.2 + 0.01  # [1%, 21%]\n"
        "        tp = self.dna.take_profit_pct * 0.5 + 0.01  # [1%, 51%]\n"
        "        open_, high, low = candle[1], candle[2], candle[3]\n"
        "        # arena-patch: stops con máximo/mínimo de la vela; si se tocan los dos, gana el stop (pesimista)\n"
        "        if pos.direction == 'long':\n"
        "            stop_px, tp_px = pos.entry_price * (1 - sl), pos.entry_price * (1 + tp)\n"
        "            if low <= stop_px:\n"
        "                self._close_position(candle, price=min(stop_px, open_))\n"
        "            elif high >= tp_px:\n"
        "                self._close_position(candle, price=max(tp_px, open_))\n"
        "        else:\n"
        "            stop_px, tp_px = pos.entry_price * (1 + sl), pos.entry_price * (1 - tp)\n"
        "            if high >= stop_px:\n"
        "                self._close_position(candle, price=max(stop_px, open_))\n"
        "            elif low <= tp_px:\n"
        "                self._close_position(candle, price=min(tp_px, open_))\n",
    ),
]

FITNESS_PATCHES = [
    (
        "from ..core.types import TradeResult, FitnessScore\n",
        "from ..core.types import TradeResult, FitnessScore\n"
        "import os  # arena-patch\n\n"
        "MIN_TRADES = int(os.getenv('DARWINIA_MIN_TRADES', '10'))  # arena-patch\n",
    ),
    (
        "            survival_bonus * 0.10\n"
        "        )\n",
        "            survival_bonus * 0.10\n"
        "        )\n"
        "        # arena-patch: pocas operaciones = suerte, no habilidad\n"
        "        if len(trades) < MIN_TRADES:\n"
        "            composite -= 0.5 * (MIN_TRADES - len(trades)) / MIN_TRADES\n",
    ),
]

FILES = {"darwinia/core/agent.py": AGENT_PATCHES, "darwinia/evolution/fitness.py": FITNESS_PATCHES}


def plan(repo: Path) -> tuple[dict[Path, str], list[str]]:
    """Devuelve (contenido nuevo por archivo, problemas). No escribe nada."""
    new_content, problems = {}, []
    for rel, patches in FILES.items():
        path = repo / rel
        if not path.exists():
            problems.append(f"no existe {rel}")
            continue
        text = path.read_text(encoding="utf-8")
        if MARK in text:
            print(f"· {rel}: ya estaba parcheado, lo dejo igual")
            continue
        for i, (old, new) in enumerate(patches, 1):
            count = text.count(old)
            if count != 1:
                problems.append(f"{rel}: el fragmento {i} aparece {count} veces (esperaba 1); Darwinia cambió")
                break
            text = text.replace(old, new)
        else:
            new_content[path] = text
    return new_content, problems


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    repo = Path(argv[0]).expanduser().resolve()
    changes, problems = plan(repo)
    if problems:
        print("No se aplicó ningún cambio:")
        for p in problems:
            print("  ✗", p)
        return 1
    if "--check" in argv:
        print("✓ Se puede aplicar a:", ", ".join(str(p.relative_to(repo)) for p in changes) or "(nada pendiente)")
        return 0
    for path, text in changes.items():
        backup = path.with_suffix(path.suffix + ".orig")
        if not backup.exists():
            backup.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
        path.write_text(text, encoding="utf-8")
        print("✓ parcheado", path.relative_to(repo), "(copia en", backup.name + ")")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
