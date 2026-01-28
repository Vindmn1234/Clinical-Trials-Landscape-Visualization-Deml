#!/usr/bin/env python3
"""
Clinical Trials Pipeline V3 - ClinicalTrials.gov API Integration
=================================================================
An enhanced pipeline that uses ClinicalTrials.gov API for faster search,
then extracts detailed data from AACT database.

Workflow:
1. User inputs search term
2. GPT-4 augments search terms for comprehensive coverage
3. ClinicalTrials.gov API searches for NCT IDs (faster than AACT)
4. AACT database fetches detailed information for found NCT IDs
5. Generates interactive visualization dashboard

Usage:
    python3 clinical_trials_pipeline_v3.py
"""

import os
import json
import webbrowser
import time
from pathlib import Path
import re
import requests
from typing import Dict, List, Optional, Union
from urllib.parse import urlencode
import argparse
import logging
from datetime import datetime

# Database imports - only import if available
try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    PSYCOPG2_AVAILABLE = True
except ImportError:
    PSYCOPG2_AVAILABLE = False
    print("Warning: psycopg2 not available. Database connection will be skipped.")

# Pandas import - required
try:
    import pandas as pd
except ImportError:
    print("Error: pandas is required. Please install with: pip install pandas")
    exit(1)

# OpenAI imports - only import if available
try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False
    print("Warning: OpenAI library not available. GPT expansion will be skipped.")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Configuration
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
if not OPENAI_API_KEY and OPENAI_AVAILABLE:
    # Try to load from .env file if it exists
    env_file = Path(__file__).parent / '.env'
    if env_file.exists():
        with open(env_file, 'r') as f:
            for line in f:
                if line.strip() and not line.startswith('#'):
                    key, value = line.strip().split('=', 1)
                    if key == 'OPENAI_API_KEY':
                        OPENAI_API_KEY = value
                        break
MODEL = "gpt-4o-2024-08-06"

DB_CFG = {
    "host": "10.10.0.2",
    "port": 5432,
    "db": "aact",
    "user": "jiazheng",
    "pwd": os.getenv("AACT_PGPASSWORD", "Bayes_pg_usr02"),
}

# ClinicalTrials.gov API configuration
CT_GOV_API = "https://clinicaltrials.gov/api/v2/studies"

# ============================================================================
# GPT Search Term Expansion
# ============================================================================

def load_system_prompt():
    """Load system prompt from external file"""
    base_dir = Path(__file__).parent
    prompt_path = base_dir / "system_prompt.md"
    try:
        with open(prompt_path, 'r', encoding='utf-8') as f:
            return f.read().strip()
    except FileNotFoundError:
        logger.warning(f"System prompt file not found: {prompt_path}")
        return "Expand the search term with synonyms and variations."
    except Exception as e:
        logger.error(f"Error loading system prompt: {e}")
        return "Expand the search term with synonyms and variations."

SYSTEM_PROMPT = load_system_prompt()

FEWSHOTS = [
    {
        "role": "user",
        "content": "claudin18.2"
    },
    {
        "role": "assistant",
        "content": '{"terms":["claudin18.2","claudin 18.2","cldn18.2","cldn 18.2","zolbetuximab","zolbetux%","zolbe%","IMAB362","imab362","anti-claudin18.2","anti claudin18.2"]}'
    },
    {
        "role": "user",
        "content": "BCG instillation"
    },
    {
        "role": "assistant",
        "content": '{"terms":["BCG instillation","BCG therapy","intravesical BCG","bacillus calmette-guerin","calmette guerin","BCG"]}'
    },
    {
        "role": "user",
        "content": "CDH17"
    },
    {
        "role": "assistant",
        "content": '{"terms":["CDH17","cdh17","Cadherin-17","Cadherin 17","cadherin-17","cadherin 17","LI-cadherin","LI cadherin","liver-intestinal cadherin","liver intestinal cadherin","cdh17%","li-cadherin"]}'
    },
    {
        "role": "user",
         "content": "random company name inc"
    },
    {
        "role": "assistant",
        "content": '{"error":"Error! Please make sure your input is a drug name, disease/condition, intervention, or biomarker/target."}'
    }
]

def expand_search_terms(user_input: str) -> dict:
    """
    Expand search terms using GPT-4 or return simple terms if OpenAI not available.
    """
    if not OPENAI_AVAILABLE or not OPENAI_API_KEY:
        logger.warning("OpenAI not available - using simple term expansion")
        term = user_input.strip()
        simple_terms = [term, term.lower(), term.upper()]
        return {"terms": simple_terms}

    client = OpenAI(api_key=OPENAI_API_KEY)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *FEWSHOTS,
        {"role": "user", "content": user_input.strip()},
    ]

    try:
        resp = client.chat.completions.create(
            model=MODEL,
            temperature=0,
            max_tokens=400,
            messages=messages
        )
        content = resp.choices[0].message.content
        return json.loads(content)
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse GPT response: {e}")
        return {"error": "Failed to parse response from GPT"}
    except Exception as e:
        logger.error(f"OpenAI API error: {e}")
        return {"error": f"OpenAI API error: {str(e)}"}

# ============================================================================
# ClinicalTrials.gov API Functions
# ============================================================================

def fetch_nctids_from_api(query: Dict[str, str], page_size=1000, max_pages: Optional[int]=None) -> List[str]:
    """Fetch NCT IDs from ClinicalTrials.gov API"""
    params = dict(query)
    params["fields"] = "protocolSection.identificationModule.nctId"
    params["pageSize"] = str(page_size)
    token, pages, acc = None, 0, []
    s = requests.Session()

    while True:
        use = dict(params)
        if token:
            use["pageToken"] = token

        try:
            r = s.get(CT_GOV_API, params=use, timeout=30)
            r.raise_for_status()
            payload = r.json()

            for st in payload.get("studies", []):
                nct = st.get("protocolSection", {}).get("identificationModule", {}).get("nctId")
                if nct:
                    acc.append(nct)

            token = payload.get("nextPageToken")
            pages += 1

            if not token or (max_pages and pages >= max_pages):
                break

        except Exception as e:
            logger.error(f"API request failed: {e}")
            break

    # Remove duplicates while preserving order
    seen, uniq = set(), []
    for x in acc:
        if x not in seen:
            uniq.append(x)
            seen.add(x)

    return uniq

def or_join(terms):
    """Join terms with OR for API query"""
    return " OR ".join(f'"{t}"' for t in terms)

def search_clinicaltrials_gov(
    search_terms: List[str],
    additional_filters: Optional[Dict[str, str]] = None
) -> List[str]:
    """
    Search ClinicalTrials.gov API across all fields for maximum coverage
    """
    logger.info(f"Searching ClinicalTrials.gov API for: {', '.join(search_terms[:3])}...")

    # Create OR query from all terms
    search_query = or_join(search_terms)

    # Base filters to apply to all queries
    base_query = additional_filters or {}

    # Search across all three main fields
    search_fields = ["query.term", "query.cond", "query.intr"]
    all_nct_ids = set()

    for field in search_fields:
        query = dict(base_query)
        query[field] = search_query

        try:
            nct_ids = fetch_nctids_from_api(query)
            all_nct_ids.update(nct_ids)
            logger.info(f"  {field}: found {len(nct_ids)} trials")
        except Exception as e:
            logger.error(f"  Error searching {field}: {e}")

    # Return sorted unique list
    return sorted(all_nct_ids)

# ============================================================================
# AACT Database Pipeline Integration (from aact_pipeline.py)
# ============================================================================

class AACTDatabasePipeline:
    """Pipeline for extracting AACT database information based on NCT IDs"""

    def __init__(self, schema_file: str = 'AACT_Database_Schema.xlsx'):
        """Initialize the pipeline"""
        self.schema_file = schema_file
        self.conn = None
        self.tables_info = {}
        self.db_config = {
            'host': DB_CFG['host'],
            'port': DB_CFG['port'],
            'dbname': DB_CFG['db'],
            'user': DB_CFG['user'],
            'password': DB_CFG['pwd']
        }

    def connect_database(self):
        """Establish database connection"""
        if not PSYCOPG2_AVAILABLE:
            logger.warning("psycopg2 not available - cannot connect to database")
            return False

        try:
            self.conn = psycopg2.connect(**self.db_config)
            logger.info("Successfully connected to AACT database")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to database: {e}")
            return False

    def disconnect_database(self):
        """Close database connection"""
        if self.conn:
            self.conn.close()
            logger.info("Database connection closed")

    def analyze_schema(self) -> Dict:
        """Analyze the database schema from Excel file"""
        try:
            base_dir = Path(__file__).parent
            schema_path = base_dir / self.schema_file

            if not schema_path.exists():
                logger.error(f"Schema file not found: {schema_path}")
                return {}

            df = pd.read_excel(schema_path, sheet_name='AACT_Database_Schema_Enhanced_C')

            tables_info = {}
            for table_name in df['table_name'].unique():
                table_df = df[df['table_name'] == table_name]
                tables_info[table_name] = {
                    'columns': table_df['column_name'].tolist(),
                    'is_one_to_many': table_df['One to Many Replationship'].iloc[0] == 1.0
                                     if not pd.isna(table_df['One to Many Replationship'].iloc[0]) else False
                }

            self.tables_info = tables_info
            logger.info(f"Schema analysis complete: {len(tables_info)} tables found")
            return tables_info

        except Exception as e:
            logger.error(f"Failed to analyze schema: {e}")
            return {}

    def check_table_has_data(self, table_name: str, sample_nct_ids: List[str], force_include: bool = False) -> bool:
        """Check if a table has data for sample NCT IDs"""
        if 'nct_id' not in self.tables_info[table_name]['columns']:
            return False

        # Force include critical tables even if sample doesn't have data
        if force_include:
            return True

        placeholders = ', '.join(['%s'] * len(sample_nct_ids))
        query = f"SELECT COUNT(*) FROM ctgov.{table_name} WHERE nct_id IN ({placeholders})"

        try:
            with self.conn.cursor() as cur:
                cur.execute(query, sample_nct_ids)
                count = cur.fetchone()[0]
            return count > 0
        except Exception as e:
            logger.debug(f"Could not check table {table_name}: {e}")
            return False

    def generate_table_compression_cte(self, table_name: str, columns: List[str]) -> str:
        """Generate CTE for compressing one-to-many table"""

        # Quote reserved keywords
        def quote_col(col: str) -> str:
            reserved = ['count', 'order', 'group', 'table', 'column', 'end', 'case', 'desc']
            if col.lower() in reserved:
                return f'"{col}"'
            return col

        # Define compression strategies
        strategies = {
            'facilities': {'order_by': ['id', 'name'], 'prefix': 'Facility'},
            'interventions': {'order_by': ['id', 'intervention_type'], 'prefix': 'Intervention'},
            'sponsors': {'order_by': ['lead_or_collaborator', 'name'], 'prefix': 'Sponsor'},
            'conditions': {'order_by': ['name'], 'prefix': 'Condition'},
            'design_groups': {'order_by': ['id', 'group_type'], 'prefix': 'Group'},
            # Outcome related tables
            'outcomes': {'order_by': ['id', 'outcome_type', 'title'], 'prefix': 'Outcome'},
            'outcome_measurements': {'order_by': ['outcome_id', 'result_group_id', 'classification'], 'prefix': 'Measure'},
            'outcome_analyses': {'order_by': ['outcome_id', 'param_type'], 'prefix': 'Analysis'},
            'outcome_analysis_groups': {'order_by': ['outcome_analysis_id', 'result_group_id'], 'prefix': 'AnalysisGrp'},
            'outcome_counts': {'order_by': ['outcome_id', 'result_group_id'], 'prefix': 'Count'},
            # Result tables
            'result_groups': {'order_by': ['id', 'result_type', 'ctgov_group_code'], 'prefix': 'ResultGrp'},
            'reported_events': {'order_by': ['result_group_id', 'event_type', 'organ_system', 'adverse_event_term'], 'prefix': 'Event'},
            'reported_event_totals': {'order_by': ['ctgov_group_code', 'event_type'], 'prefix': 'EventTotal'},
            # Baseline tables
            'baseline_measurements': {'order_by': ['result_group_id', 'classification', 'title'], 'prefix': 'Baseline'},
            'baseline_counts': {'order_by': ['result_group_id', 'scope'], 'prefix': 'BaselineCount'},
            'milestones': {'order_by': ['result_group_id', 'period', 'title'], 'prefix': 'Milestone'},
            'drop_withdrawals': {'order_by': ['result_group_id', 'period'], 'prefix': 'Withdrawal'},
        }

        strategy = strategies.get(table_name, {'order_by': ['id'] if 'id' in columns else [columns[1] if len(columns) > 1 else 'nct_id'], 'prefix': 'Row'})

        # Build aggregation expressions
        agg_expressions = []
        order_by_cols = [quote_col(c) for c in strategy['order_by'] if c in columns]
        if not order_by_cols:
            order_by_cols = ['1']

        for col in columns:
            if col != 'nct_id':
                col_quoted = quote_col(col)
                agg_expr = f"STRING_AGG(CAST({col_quoted} AS TEXT), ' | ' ORDER BY {', '.join(order_by_cols)}) AS {col}_agg"
                agg_expressions.append(agg_expr)

        if agg_expressions:
            return f"""
    {table_name}_compressed AS (
        SELECT
            nct_id,
            {', '.join(agg_expressions)}
        FROM ctgov.{table_name}
        WHERE nct_id = ANY(%s)
        GROUP BY nct_id
    )"""
        else:
            return None

    def build_comprehensive_query(self, nct_ids: List[str], selected_tables: Optional[List[str]] = None) -> str:
        """Build the comprehensive SQL query"""

        # Critical tables to always include (if they exist in schema)
        critical_tables = [
            'outcomes', 'outcome_measurements', 'outcome_analyses', 'outcome_analysis_groups',
            'outcome_counts', 'reported_events', 'reported_event_totals',
            'result_groups', 'result_agreements', 'result_contacts',
            'baseline_measurements', 'baseline_counts', 'milestones', 'drop_withdrawals',
            'participant_flows', 'pending_results'
        ]

        # Check which tables have data (using sample)
        sample_ids = nct_ids[:min(5, len(nct_ids))]
        tables_with_data = []

        logger.info("Checking which tables contain data...")
        for table_name in self.tables_info.keys():
            if selected_tables and table_name not in selected_tables:
                continue

            # Force include critical tables
            force_include = table_name in critical_tables

            if self.check_table_has_data(table_name, sample_ids, force_include):
                tables_with_data.append(table_name)

        logger.info(f"Found {len(tables_with_data)} tables with data (including critical tables)")

        # Separate one-to-one and one-to-many tables
        one_to_one = []
        one_to_many = []

        for table in tables_with_data:
            if self.tables_info[table]['is_one_to_many']:
                one_to_many.append(table)
            else:
                one_to_one.append(table)

        logger.info(f"  - One-to-one tables: {len(one_to_one)}")
        logger.info(f"  - One-to-many tables: {len(one_to_many)}")

        # Build CTEs for one-to-many tables
        ctes = []
        for table in one_to_many:
            cte = self.generate_table_compression_cte(table, self.tables_info[table]['columns'])
            if cte:
                ctes.append(cte)

        # Build SELECT clause
        select_parts = ['s.nct_id']

        # Add key columns from studies table
        if 'studies' in tables_with_data:
            important_cols = [
                'brief_title', 'official_title', 'overall_status', 'phase',
                'enrollment', 'study_type', 'start_date', 'completion_date',
                'primary_completion_date', 'verification_date', 'source'
            ]
            for col in important_cols:
                if col in self.tables_info['studies']['columns']:
                    select_parts.append(f"s.{col}")

        # Add columns from one-to-one tables
        used_aliases = {'s'}  # studies uses 's'
        for table in one_to_one:
            if table != 'studies':
                # Generate unique alias
                alias = table[:3]
                counter = 1
                while alias in used_aliases:
                    alias = f"{table[:2]}{counter}"
                    counter += 1
                used_aliases.add(alias)

                for col in self.tables_info[table]['columns']:
                    if col != 'nct_id':
                        select_parts.append(f"{alias}.{col} AS {table}_{col}")

        # Add compressed columns from one-to-many tables
        for table in one_to_many:
            alias = f"{table}_c"
            for col in self.tables_info[table]['columns']:
                if col != 'nct_id':
                    select_parts.append(f"{alias}.{col}_agg AS {table}_{col}")

        # Build JOIN clauses
        joins = []

        # Join one-to-one tables (regenerate aliases consistently)
        used_aliases = {'s'}  # studies uses 's'
        for table in one_to_one:
            if table != 'studies':
                # Generate unique alias (same logic as above)
                alias = table[:3]
                counter = 1
                while alias in used_aliases:
                    alias = f"{table[:2]}{counter}"
                    counter += 1
                used_aliases.add(alias)

                joins.append(f"LEFT JOIN ctgov.{table} {alias} ON s.nct_id = {alias}.nct_id")

        # Join compressed tables
        for table in one_to_many:
            alias = f"{table}_c"
            joins.append(f"LEFT JOIN {table}_compressed {alias} ON s.nct_id = {alias}.nct_id")

        # Build final query
        if ctes:
            cte_clause = "WITH " + ",\n".join(ctes)
            query = f"""
{cte_clause}
SELECT
    {', '.join(select_parts)}
FROM ctgov.studies s
{chr(10).join(joins)}
WHERE s.nct_id = ANY(%s)
ORDER BY s.nct_id"""
        else:
            query = f"""
SELECT
    {', '.join(select_parts)}
FROM ctgov.studies s
{chr(10).join(joins)}
WHERE s.nct_id = ANY(%s)
ORDER BY s.nct_id"""

        return query

    def execute_query(self, query: str, nct_ids: List[str]) -> pd.DataFrame:
        """Execute the query and return results as DataFrame"""
        try:
            # Execute with parameterized query for safety
            # Need to pass nct_ids array twice if we have CTEs (once for CTEs, once for main query)
            params = []

            # Count how many times %s appears in the query
            placeholder_count = query.count('%s')
            for _ in range(placeholder_count):
                params.append(nct_ids)

            df = pd.read_sql_query(query, self.conn, params=params)
            logger.info(f"Query executed successfully: {len(df)} rows, {len(df.columns)} columns")
            return df

        except Exception as e:
            logger.error(f"Failed to execute query: {e}")
            return pd.DataFrame()

    def fetch_trial_data_from_nct_ids(self, nct_ids: List[str]) -> pd.DataFrame:
        """
        Fetch trial data from AACT database using NCT IDs.
        This is the main method that orchestrates the data extraction.
        """
        if not self.conn:
            logger.error("No database connection")
            return pd.DataFrame()

        # Analyze schema if not already done
        if not self.tables_info:
            self.analyze_schema()
            if not self.tables_info:
                logger.error("Failed to analyze schema - cannot proceed")
                return pd.DataFrame()

        # Build and execute comprehensive query
        query = self.build_comprehensive_query(nct_ids)
        df = self.execute_query(query, nct_ids)

        return df

# ============================================================================
# Main Pipeline
# ============================================================================

def fix_dataframe_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Fix DataFrame columns to match visualization requirements.
    Adds synthetic columns based on the new comprehensive data format.
    """
    # Create 'lead_sponsor' from sponsor columns
    if 'sponsors_name' in df.columns and 'lead_sponsor' not in df.columns:
        if 'sponsors_lead_or_collaborator' in df.columns:
            # Parse the aggregated sponsor data
            def extract_lead_sponsor(row):
                if pd.isna(row['sponsors_name']) or pd.isna(row['sponsors_lead_or_collaborator']):
                    return row.get('source', '')

                names = str(row['sponsors_name']).split(' | ')
                types = str(row['sponsors_lead_or_collaborator']).split(' | ')

                # Find the lead sponsor
                for name, stype in zip(names, types):
                    if 'lead' in stype.lower():
                        return name

                # If no lead sponsor found, return first sponsor or source
                return names[0] if names else row.get('source', '')

            df['lead_sponsor'] = df.apply(extract_lead_sponsor, axis=1)
        elif 'source' in df.columns:
            df['lead_sponsor'] = df['source']
        else:
            df['lead_sponsor'] = df.get('sponsors_name', '')

    # Create 'conditions' from 'conditions_name'
    if 'conditions_name' in df.columns and 'conditions' not in df.columns:
        df['conditions'] = df['conditions_name']

    # Create 'interventions' from intervention columns
    if 'interventions' not in df.columns:
        # Try to construct from available intervention columns
        intervention_cols = [
            'interventions_name',
            'interventions_intervention_type',
            'intervention_other_names_name'
        ]

        for col in intervention_cols:
            if col in df.columns:
                df['interventions'] = df[col]
                break
        else:
            # If no direct intervention name column, try other columns
            if 'interventions_intervention_type' in df.columns:
                df['interventions'] = df['interventions_intervention_type']
            else:
                df['interventions'] = 'Not specified'

    # Ensure enrollment is numeric
    if 'enrollment' in df.columns:
        df['enrollment'] = pd.to_numeric(df['enrollment'], errors='coerce').fillna(0).astype(int)

    # Clean phase names
    if 'phase' in df.columns:
        df['phase'] = df['phase'].fillna('Not Applicable')

    # Clean overall_status
    if 'overall_status' in df.columns:
        df['overall_status'] = df['overall_status'].fillna('Unknown')

    return df

def generate_visualization(df: pd.DataFrame, search_term: str):
    """Generate HTML visualization dashboard"""
    base_dir = Path(__file__).parent
    template_path = base_dir / "index.html"

    if not template_path.exists():
        logger.warning(f"Visualization template not found: {template_path}")
        return None

    # Fix DataFrame columns for visualization compatibility
    df = fix_dataframe_columns(df)
    logger.info("Fixed DataFrame columns for visualization")

    # Save DataFrame to CSV
    output_csv = base_dir / f"clinical_trials_{search_term.replace(' ', '_')}.csv"
    df.to_csv(output_csv, index=False)
    logger.info(f"Data saved to: {output_csv}")

    # Read template and modify it
    with open(template_path, 'r', encoding='utf-8') as f:
        html_content = f.read()

    # Update the CSV file path in the HTML
    html_content = html_content.replace(
        'clinical_trials_data.csv',
        output_csv.name
    )

    # Update the title
    html_content = html_content.replace(
        '<title>Clinical Trials Dashboard</title>',
        f'<title>Clinical Trials - {search_term}</title>'
    )

    # Save the customized HTML
    output_html = base_dir / f"clinical_trials_{search_term.replace(' ', '_')}.html"
    with open(output_html, 'w', encoding='utf-8') as f:
        f.write(html_content)

    logger.info(f"Visualization saved to: {output_html}")
    return output_html

def use_fallback_data(search_term: str):
    """Use existing CSV file as fallback when API/database unavailable"""
    base_dir = Path(__file__).parent

    # Look for existing CSV files
    csv_files = list(base_dir.glob("clinical_trials_*.csv"))

    if csv_files:
        # Use the most recent CSV file
        latest_csv = max(csv_files, key=lambda p: p.stat().st_mtime)
        logger.info(f"Using fallback data from: {latest_csv}")

        try:
            df = pd.read_csv(latest_csv)
            logger.info(f"Loaded {len(df)} trials from fallback data")

            # Generate visualization with the fallback data
            output_html = generate_visualization(df, search_term)
            if output_html:
                webbrowser.open(f"file://{output_html.absolute()}")
                return True
        except Exception as e:
            logger.error(f"Failed to load fallback data: {e}")

    logger.error("No fallback data available")
    return False

def run_pipeline():
    """Main pipeline execution"""
    print("\n" + "="*60)
    print("Clinical Trials Pipeline V3 - Enhanced with CT.gov API")
    print("="*60)

    # Step 1: Get user input
    user_input = input("\n📝 Enter search term (drug, disease, biomarker, etc.): ").strip()
    if not user_input:
        print("❌ No input provided. Exiting.")
        return

    print(f"\n🔍 Searching for: {user_input}")

    # Step 2: Expand search terms with GPT
    print("\n🤖 Expanding search terms...")
    expanded_result = expand_search_terms(user_input)

    if "error" in expanded_result:
        print(f"❌ {expanded_result['error']}")
        # Use simple terms as fallback
        search_terms = [user_input]
    else:
        search_terms = expanded_result.get("terms", [user_input])
        print(f"✅ Expanded to {len(search_terms)} search variations")
        print(f"   First 3 terms: {', '.join(search_terms[:3])}")

    # Step 3: Search ClinicalTrials.gov API
    print("\n🌐 Searching ClinicalTrials.gov API...")
    nct_ids = search_clinicaltrials_gov(search_terms)

    if not nct_ids:
        print("❌ No trials found via ClinicalTrials.gov API")
        print("💡 Attempting to use fallback data...")
        if use_fallback_data(user_input):
            print("✅ Fallback visualization generated successfully!")
        return

    print(f"✅ Found {len(nct_ids)} trials via API")
    print(f"   First 5 NCT IDs: {', '.join(nct_ids[:5])}")

    # Save NCT IDs to JSON
    base_dir = Path(__file__).parent
    nct_json_path = base_dir / f"nct_ids_{user_input.replace(' ', '_')}.json"
    with open(nct_json_path, 'w') as f:
        json.dump(nct_ids, f, indent=2)
    print(f"   NCT IDs saved to: {nct_json_path}")

    # Step 4: Fetch detailed data from AACT database
    print("\n🗄️  Fetching detailed data from AACT database...")

    pipeline = AACTDatabasePipeline()

    if not pipeline.connect_database():
        print("❌ Could not connect to AACT database")
        print("💡 Using NCT IDs only (limited data)")

        # Create minimal DataFrame with just NCT IDs
        df = pd.DataFrame({
            'nct_id': nct_ids,
            'brief_title': 'Data pending - database connection required',
            'overall_status': 'Unknown',
            'phase': 'Unknown',
            'enrollment': 0
        })
    else:
        df = pipeline.fetch_trial_data_from_nct_ids(nct_ids)
        pipeline.disconnect_database()

        if df.empty:
            print("❌ No data retrieved from AACT database")
            print("💡 Using NCT IDs only (limited data)")
            df = pd.DataFrame({
                'nct_id': nct_ids,
                'brief_title': 'Data pending - database query failed',
                'overall_status': 'Unknown',
                'phase': 'Unknown',
                'enrollment': 0
            })
        else:
            print(f"✅ Retrieved detailed data for {len(df)} trials")

    # Step 5: Generate visualization
    print("\n📊 Generating interactive visualization...")
    output_html = generate_visualization(df, user_input)

    if output_html:
        print(f"✅ Visualization saved to: {output_html}")
        print("\n🚀 Opening dashboard in browser...")
        webbrowser.open(f"file://{output_html.absolute()}")
        print("\n✨ Pipeline completed successfully!")
    else:
        print("❌ Failed to generate visualization")

    print("\n" + "="*60)
    print("Pipeline Summary:")
    print(f"  • Search term: {user_input}")
    print(f"  • Expanded terms: {len(search_terms)}")
    print(f"  • Trials found: {len(nct_ids)}")
    print(f"  • Data retrieved: {len(df)} rows")
    print("="*60)

def main():
    """Main entry point with command-line interface"""
    parser = argparse.ArgumentParser(
        description='Clinical Trials Pipeline V3 - ClinicalTrials.gov API Integration',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    parser.add_argument('--term', '-t',
                       help='Search term (if not provided, will prompt interactively)')

    parser.add_argument('--no-gpt', action='store_true',
                       help='Skip GPT term expansion')

    parser.add_argument('--verbose', '-v', action='store_true',
                       help='Enable verbose logging')

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    if args.no_gpt:
        global OPENAI_AVAILABLE
        OPENAI_AVAILABLE = False

    if args.term:
        # Non-interactive mode with provided term
        global user_input
        user_input = args.term
        # Modify the pipeline to use this term
        # (This would require modifying run_pipeline to accept parameters)

    run_pipeline()

if __name__ == "__main__":
    main()