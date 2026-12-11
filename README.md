# little-gantt

### A little project scheduler with a surprisingly large appetite for rectangles.

Because apparently, drawing rectangles on a calendar can become a whole engineering project.

And reinventing every wheel from scratch wasn't particularly appealing. Besides, who even is coding in 2026 lol.

## So, what is this thing?

`little-gantt` is a JSON-driven Gantt chart and project life-cycle PDF generator.

The idea is quite simple:

**📦 JSON describes the project. Python does the maths. The PDF does the presentation.**

Instead of hardcoding project details into the scheduling engine, the project information lives in a structured JSON file. Tasks, durations, dependencies, dates, calendar settings, themes and life-cycle activities are all described there.

The Python script reads that information, works out the schedule and generates the PDF.

This separation is intentional. You can describe a completely different project without rewriting the scheduling logic. You can also use an AI assistant to help draft or populate the JSON because structured data is considerably easier to generate and review than an entire scheduling program.

Of course, generated JSON still needs checking. An AI assistant can confidently give you a beautifully formatted schedule for a project that makes absolutely no sense. And yes, I used AI to generate the sample json but isn't privacy a whole other thing these days?

## What can it do?

### 1. Actual scheduling calculations

This isn't just a collection of coloured rectangles positioned on a page.

The engine calculates:

- Forward and backward scheduling passes.
- Task start and finish dates.
- Working-day durations.
- Early and late scheduling information.
- Total float.
- Critical-path identification.

The critical path is calculated from the task relationships rather than manually assigned colours.

### 2. Task dependencies

Four dependency types are supported:

| Dependency | Meaning |
|---|---|
| FS | Finish to Start |
| SS | Start to Start |
| FF | Finish to Finish |
| SF | Start to Finish |

You can also specify leads and lags.

For example:

```json
"predecessors": [
    "A1",
    "B1SS+5d",
    "C2FS-3d"
]
```

This allows activities to overlap, wait for one another, or follow more complicated sequencing arrangements.

### 3. A configurable working calendar

The project calendar supports:

- Configurable working days.
- Public holidays and other non-working dates.
- Optional weekend shading.

You don't have to pretend every project operates Monday to Friday. The calendar can be configured to suit the actual programme.

### 4. Three ways to present the output

The generator supports four CLI modes:

| Mode | Output |
|---|---|
| `gantt` | Gantt chart only |
| `lifecycle` | Project life-cycle view only |
| `both` | Gantt chart and life-cycle view on separate pages |
| `combined` | Gantt chart and life-cycle view on one page |

The default is `both`, producing a two-page PDF.

### 5. Ten built-in colour themes

Because functionality is important, but so is making things look good.

The built-in themes are:

| Theme | General appearance |
|---|---|
| `classic` | MS Project-inspired blue, red and green |
| `ocean` | Navy, sky blue, rose and mint |
| `forest` | Green, amber and lavender |
| `plum` | Purple, pink and teal |
| `graphite` | Muted greys with red and green accents |
| `neon` | Electric cyan, magenta and acid lime |
| `citrus` | Lime, tangerine and sky blue |
| `candy` | Bubblegum pink, scarlet and mint |
| `ultraviolet` | Deep violet, hot rose and jade |
| `riso` | Risograph-inspired colours and deliberately misregistered outlines |
| `brutalist` | Black-and-white geometry with striking red critical tasks |

And if none of those quite fits, you can override individual colours using hexadecimal values in the JSON configuration.

> [!TIP]
> Personally, I ADORE CITRUS and CANDY themes; they just make me feel like I'm not doing anything serious :)

### 6. JSON-driven project life-cycle views

The life-cycle section can be configured independently or linked to the calculated task schedule.

You can define activities using:

- Explicit month positions and durations.
- Task IDs, allowing the engine to derive their positions from the calculated schedule.
- Phase codes, allowing groups of tasks to be represented together.

This means the life-cycle view doesn't have to be manually redrawn every time the schedule changes.

## A little preview

![Combined Gantt chart and project life-cycle preview](sample_data.png)

Have a look at the sample output:

- [Combined sample PDF](sample_data_combined.pdf)
- [Sample project JSON](sample_data.json)

## Getting started

### Requirements

- [ReportLab](https://www.reportlab.com/) for PDF generation.
- [uv](https://docs.astral.sh/uv/) for environment and dependency management.

> [!IMPORTANT]
> Other Python versions have not yet been tested and Python 3.15.2 was used to develop this project.

### Installation

Clone the repository:

```bash
git clone https://github.com/pebble-bouncer/little-gantt.git
cd little-gantt
```

Create a virtual environment and install the dependencies:

```bash
uv venv
uv pip install -r requirements.txt
```

Activate the environment:

```bash
source .venv/bin/activate
```

## Usage

All you really need is a Python script and a JSON project definition.

### Generate the default two-page PDF

```bash
python gantt.py --input sample_data.json
```

### Generate a combined one-page layout

```bash
python gantt.py --input sample_data.json --mode combined
```

### Generate only the Gantt chart

```bash
python gantt.py --input sample_data.json --mode gantt
```

### Generate only the life-cycle view

```bash
python gantt.py --input sample_data.json --mode lifecycle
```

### Print the calculated schedule in the terminal

```bash
python gantt.py --input sample_data.json --mode combined --table
```

### Specify a custom output filename

```bash
python gantt.py --input sample_data.json --output my_project.pdf
```

By default, the generated PDF is placed beside the input JSON file.

## The JSON is the interesting part

One of the main design decisions was keeping the project definition separate from the scheduling engine.

The JSON describes *what the project looks like*:

- What activities exist?
- How long do they take?
- When should they start?
- Which activities depend on others?
- Which calendar should be used?
- How should the output be presented?

The Python engine determines *what that information means mathematically*.

This makes the project easier to extend, reuse and automate. It also creates an interesting opportunity for AI-assisted project setup: provide an activity list, a project description or an existing programme, and use an AI assistant to help translate that information into the JSON structure.

The engine remains responsible for the calculations.

## Current limitations and future ideas

There is still plenty to improve:

- More comprehensive input validation and error reporting.
- Additional layout and presentation controls.
- Font customisation.
- More flexibility in page composition.
- Better handling of unusual scheduling constraints.
- The other unknows that I never forsaw.

This is an evolving project, not a finished commercial scheduling suite. There are rough edges, and there are features I would still like to explore but I am happy with what I have for now; and until necessity pushes me out of my comfort zone, I will just stick with what I got.

## Acknowledgements

Built with Python, ReportLab, a little AI-assisted technical development, and an unreasonable desire to control how a Gantt chart looks.

The project is an exercise in understanding, testing and building something useful and then using the tools under my belt to make them into reality.

---

*Made with curiosity, a few questionable design decisions, and a healthy appreciation for well-organised rectangles.*