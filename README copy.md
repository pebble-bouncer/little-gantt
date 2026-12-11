# 🎨 Gantt AI — Making Project Schedules Less Painful

*Because apparently, drawing rectangles on a calendar can become a whole engineering project.*

---

## 👋 So, what is this thing?

It started with a simple assignment: **make a Gantt chart.**

There was just one small problem. I was expected to use Microsoft Project, and I was working on Linux without a licence.

I wasn't particularly interested in sailing the high seas for a questionable copy of proprietary software, so I went looking for alternatives.

Enter [GanttProject](https://www.ganttproject.biz/).

It was a pretty good starting point! I could organise tasks, establish dependencies and export the schedule as CSV. Lovely.

But then came the inevitable *"I wish it could also do this..."*

And then another.

And another.

Eventually, I realised that getting the output I wanted would probably take less effort if I just built the thing myself.

So, here we are.

**Gantt AI** is my little Python-powered attempt at building a flexible project scheduling and PDF generation tool. It started as a workaround for a work assignment and gradually grew into something considerably more interesting.

There was also some AI-assisted programming involved because deadlines are a thing, and reinventing every wheel from scratch wasn't particularly appealing plus, who even is coding in 2026 lol.

## What can it actually do?

Well, quite a bit more than draw bars on a timeline!

### It actually does the scheduling maths

The Python engine handles the scheduling calculations rather than relying on manually positioned chart elements.

It performs:

- Forward and backward scheduling passes.
- Automatic start and finish date calculations.
- Working-day duration calculations.
- Total float calculations.
- Critical path identification.

In other words, it knows which activities can move around and which ones are holding the entire programme hostage.

### 🔗 Dependencies aren't just Finish-to-Start

There are four supported dependency types:

| Dependency | What it means |
|---|---|
| FS | Finish-to-Start |
| SS | Start-to-Start |
| FF | Finish-to-Finish |
| SF | Start-to-Finish |

And yes, it supports leads and lags!

For example:

```json
"predecessors": [
    "A1",
    "B1SS+3d",
    "C2FS-2d"
]
```

This lets activities wait for one another, overlap, or follow more complicated scheduling relationships.

### 📅 Your calendar, your rules

Not every project follows a Monday-to-Friday calendar.

You can configure:

- Working days of the week.
- Public holidays and other non-working dates.
- Weekend shading on the chart.
- Task durations and dependency offsets in working days.

The scheduling engine takes these settings into account when calculating dates.

### 🎭 Three ways to look at your project

Sometimes you need the details. Sometimes you just want the bigger picture. Sometimes you need both.

The generator supports three presentation modes:

**1. The Gantt Chart**

The detailed view: activities, durations, dependencies, dates, progress and scheduling information.

**2. The Project Lifecycle**

A month-level overview of the project's implementation and post-completion activities.

**3. The Combined View**

Both charts brought together into a single-page presentation.

All three are generated as PDF documents in A3 landscape format.

### 🎨 A little colour never hurt anyone

Nobody said project schedules have to look boring.

There are five predefined themes:

- `classic`
- `ocean`
- `forest`
- `plum`
- `graphite`

You can also define your own colour palette using hexadecimal colour values.

Other layout options include row heights, float visibility and dependency labels.

### 📦 JSON in, PDF out

This is probably my favourite part.

The project definition is separated from the actual Python implementation.

You provide a JSON file containing your project information, tasks, dependencies, calendar settings and lifecycle activities.

The generator takes care of the rest.

No need to modify the scheduling engine every time you have a different project to work on.

---

## 🖼️ Have a look!

Here is an example generated using the included sample configuration.

![Combined Gantt Chart and Project Lifecycle](sample_data.png)

Want to inspect the actual output?

[📄 Download the sample PDF](sample_data_combined.pdf)

And if you're curious about the input that produced it:

[🧾 Have a look at sample_data.json](sample_data.json)

## 🛠️ Getting started

A few things you'll need:

- Python 3.15 (the version used during development).
- [uv](https://docs.astral.sh/uv/) for managing the environment.
- ReportLab for PDF generation.

### 1. Clone the repository

```bash
git clone https://github.com/pebble-bouncer/gantt-ai.git
cd gantt-ai
```

### 2. Create a virtual environment

```bash
uv venv --python 3.15
```

### 3. Install the dependency

```bash
uv pip install reportlab
```

### 4. Activate the environment

```bash
source .venv/bin/activate
```

And that's it! You're ready to generate some charts.

## 🏃 Let's generate something!

The generator accepts a JSON configuration through the `--input` argument.

```bash
python gantt.py --input sample_data.json
```

A few other tricks:

| Command | What happens |
|---|---|
| `--mode combined` | Gantt + lifecycle on one page |
| `--mode gantt` | Gantt chart only |
| `--mode lifecycle` | Lifecycle chart only |
| No mode specified | Gantt and lifecycle on separate pages |
| `--table` | Print the calculated schedule in the terminal |
| `--output out.pdf` | Specify the output filename |

For example, to generate the combined chart and print the scheduling calculations:

```bash
python gantt.py --input sample_data.json --mode combined --table
```

## 🧩 Want to customise a project?

That's what the JSON configuration is for!

There are three main sections:

- `project`: Titles, dates, calendar settings, layout and themes.
- `tasks`: Activities, durations, dependencies, progress and scheduling constraints.
- `lifecycle`: Implementation phases, milestone groupings and post-completion activities.

The included `sample_data.json` contains a working example and documents the structure you can use to build your own schedules.

You can change the project entirely without having to rewrite `gantt.py`.

## 🚧 Things I haven't figured out yet

It's not perfect. There are still a few things on my wishlist:

- [ ] Add organisation logos and branding.
- [ ] Make fonts and typography configurable.
- [ ] Improve JSON validation and error messages.
- [ ] Add more page sizes and layout options.
- [ ] Expand automated tests for the scheduling engine.
- [ ] Make the command-line interface even friendlier.

There is still room to tinker!

## 🤝 Contributions, questions and random ideas

This started as a solution to a very specific problem, but there's no reason it should remain limited to that.

Feel free to clone it, experiment with the configuration, break things (preferably in a controlled environment), and suggest improvements.

Bug reports, questions, contributions and constructive criticism are all welcome.

---

**Made with Python, curiosity, and an unreasonable desire to control how a Gantt chart looks.** 🐍