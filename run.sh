#!/bin/bash
# Clinical Trials Pipeline - Run Script
# Usage: ./run.sh [options]

echo "======================================================"
echo "Clinical Trials Pipeline"
echo "======================================================"
echo ""
echo "This pipeline uses:"
echo "  1. ClinicalTrials.gov API for fast NCT ID search"
echo "  2. AACT database for detailed trial information"
echo "  3. GPT-4 for intelligent term expansion"
echo ""

# Run the pipeline
python3 clinical_trials_pipeline.py "$@"

# Check exit status
if [ $? -eq 0 ]; then
    echo ""
    echo "Pipeline completed successfully!"
else
    echo ""
    echo "Pipeline encountered an error. Please check the logs."
fi
