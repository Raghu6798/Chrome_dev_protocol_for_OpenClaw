from rich.console import Console
from rich.text import Text
from rich.panel import Panel
from rich.align import Align
from rich.console import Group
from rich.markdown import Markdown

console = Console()

def print_welcome_banner():
    word_browser = Text(
            "██████╗ ██████╗  ██████╗ ██╗    ██╗███████╗███████╗██████╗\n"
            "██╔══██╗██╔══██╗██╔═══██╗██║    ██║██╔════╝██╔════╝██╔══██╗\n"
            "██████╔╝██████╔╝██║   ██║██║ █╗ ██║███████╗█████╗  ██████╔╝\n"
            "██╔══██╗██╔══██╗██║   ██║██║███╗██║╚════██║██╔══╝  ██╔══██╗\n"
            "██████╔╝██║  ██║╚██████╔╝╚███╔███╔╝███████║███████╗██║  ██║\n"
            "╚═════╝ ╚═╝  ╚═╝ ╚═════╝  ╚══╝╚══╝ ╚══════╝╚══════╝╚═╝  ╚═╝",
            style="#93C572",
        )
    word_auto = Text(
            "█████╗ ██╗   ██╗████████╗ ██████╗\n"
            "██╔══██╗██║   ██║╚══██╔══╝██╔═══██╗\n"
            "███████║██║   ██║   ██║   ██║   ██║\n"
            "██╔══██║██║   ██║   ██║   ██║   ██║\n"
            "██║  ██║╚██████╔╝   ██║   ╚██████╔╝\n"
            "╚═╝  ╚═╝ ╚═════╝    ╚═╝    ╚═════╝",
            style="#93C572",
        )
    word_mation = Text(
            "███╗   ███╗ █████╗ ████████╗██╗ ██████╗ ███╗   ██╗\n"
            "████╗ ████║██╔══██╗╚══██╔══╝██║██╔═══██╗████╗  ██║\n"
            "██╔████╔██║███████║   ██║   ██║██║   ██║██╔██╗ ██║\n"
            "██║╚██╔╝██║██╔══██║   ██║   ██║██║   ██║██║╚██╗██║\n"
            "██║ ╚═╝ ██║██║  ██║   ██║   ██║╚██████╔╝██║ ╚████║\n"
            "╚═╝     ╚═╝╚═╝  ╚═╝   ╚═╝   ╚═╝ ╚═════╝ ╚═╝  ╚═══╝",
            style="#93C572",
        )
    word_agent = Text(
            "█████╗  ██████╗ ███████╗███╗   ██╗████████╗\n"
            "██╔══██╗██╔════╝ ██╔════╝████╗  ██║╚══██╔══╝\n"
            "███████║██║  ███╗█████╗  ██╔██╗ ██║   ██║\n"
            "██╔══██║██║   ██║██╔══╝  ██║╚██╗██║   ██║\n"
            "██║  ██║╚██████╔╝███████╗██║ ╚████║   ██║\n"
            "╚═╝  ╚═╝ ╚═════╝ ╚══════╝╚═╝  ╚═══╝   ╚═╝",
            style="#93C572",
        )
    welcome_message = Text(
            "\\n  Welcome to Browser Automation Agent  \\n",
            style="bold white", justify="center",
        )
    panel_content = Group(
            Align.center(word_browser),
            Text(""),
            Align.center(word_auto),
            Align.center(word_mation),
            Text(""),
            Align.center(word_agent),
            Align.center(welcome_message),
        )
    panel = Panel(
            panel_content,
            title="[bold orange1] Browser Automation Agent [/bold orange1]  [dim]v0.1.0[/dim]",
            subtitle="[orange1]AI-Powered Dev Assistant[/orange1]",
            border_style="orange1",
            expand=True,
            padding=(1, 4),
        )
    console.print(panel)

def print_agent_response(content: str):
    console.print(Panel(Markdown(content or ""), title="[bold cyan]Agent Response[/bold cyan]", border_style="cyan"))
