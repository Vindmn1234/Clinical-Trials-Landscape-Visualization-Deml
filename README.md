# Clinical Trials Pipeline & Dashboard

A complete end-to-end solution for clinical trials analysis that combines **ClinicalTrials.gov API** for fast search with the **AACT database** for comprehensive data extraction.

## Features

- **Fast Search**: Uses ClinicalTrials.gov API for rapid NCT ID retrieval
- **Comprehensive Data**: Extracts 250+ columns from 40+ AACT database tables
- **Smart Search**: GPT-4 powered term expansion for comprehensive results
- **Interactive Dashboard**: Auto-generated visualizations with Plotly.js
- **Robust Fallbacks**: Works even without OpenAI or database access

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Run the pipeline
./run.sh
# Or directly:
python3 clinical_trials_pipeline.py
```

## How It Works

1. **User Input**: Enter any search term (drug name, disease, biomarker, intervention)

2. **GPT-4 Expansion**: Your term gets intelligently expanded to include:
   - Synonyms and alternative names
   - Common abbreviations and code names
   - Spelling variations and wildcards

3. **ClinicalTrials.gov API**: Fast retrieval of matching NCT IDs across:
   - Study titles and descriptions
   - Interventions and drugs
   - Medical conditions

4. **AACT Database Extraction**: Detailed data for each NCT ID:
   - Analyzes 46 AACT tables
   - Extracts 250+ columns of structured data
   - Handles one-to-many relationships with aggregation

5. **Auto-Visualization**: Results automatically generate a dashboard with:
   - Key metrics (total trials, enrollment, sponsors)
   - Interactive charts (phases, statuses, drug types)
   - Filterable data table
   - Sponsor and disease analysis

## Command Line Options

```bash
# Interactive mode (default)
python3 clinical_trials_pipeline.py

# With specific search term
python3 clinical_trials_pipeline.py --term "pembrolizumab"

# Without GPT expansion
python3 clinical_trials_pipeline.py --no-gpt

# Verbose logging
python3 clinical_trials_pipeline.py --verbose
```

## Output Files

For a search term like "pembrolizumab":
- `clinical_trials_pembrolizumab.csv` - Full data export
- `clinical_trials_pembrolizumab.html` - Interactive dashboard

Sample outputs are available in the `sample_output/` directory.

## Project Structure

```
.
├── clinical_trials_pipeline.py  # Main pipeline script
├── system_prompt.md                # GPT expansion prompt
├── AACT_Database_Schema.xlsx       # Database schema definition
├── index.html                      # Dashboard template
├── csvLoader.js                    # Data processing for visualization
├── requirements.txt                # Python dependencies
├── run.sh                          # Launcher script
└── sample_output/                  # Example outputs
    ├── clinical_trials_claudin18.2.csv
    ├── clinical_trials_claudin18.2.html
    └── clinical_trials_pembrolizumab.html
```

## Requirements

### Required
- Python 3.6+
- pandas
- requests

### Optional (with fallbacks)
- psycopg2-binary - For AACT database connection
- openai - For GPT-4 term expansion
- openpyxl - For reading schema file

## Installation

```bash
# Clone the repository
git clone <repository-url>
cd clinical-trials-pipeline

# Install dependencies
pip install -r requirements.txt

# Set up environment variables (optional)
cp .env.example .env
# Edit .env with your API keys
```

## Environment Variables

Create a `.env` file with:
```
OPENAI_API_KEY=your_openai_api_key
AACT_PGPASSWORD=your_database_password
```

## Search Examples

- **Drug names**: `pembrolizumab`, `zolbetuximab`, `claudin18.2`
- **Diseases**: `gastric cancer`, `pancreatic adenocarcinoma`
- **Biomarkers**: `CDH17`, `HER2`, `PD-L1`
- **Interventions**: `CAR-T therapy`, `immunotherapy`

## Dashboard Features

The interactive dashboard includes:
- **Overview**: Key metrics (total trials, active trials, enrollment, sponsors)
- **Phase Analysis**: Clinical trial phase distribution
- **Drug Types**: Analysis of intervention types (ADC, CAR-T, Antibodies, etc.)
- **Sponsors**: Top sponsors by trial count and enrollment
- **Disease Types**: Condition distribution and indication analysis
- **Data Explorer**: Interactive table with search and filtering

## Technical Stack

- **Backend**: Python with pandas for data processing
- **Frontend**: Vanilla JavaScript with Plotly.js charts
- **Styling**: Tailwind CSS
- **Data**: AACT PostgreSQL database + ClinicalTrials.gov API

## License

MIT License
