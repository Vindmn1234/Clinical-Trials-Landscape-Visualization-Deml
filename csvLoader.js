// CSV Data Loader for Clinical Trials Visualization
class CSVLoader {
    constructor() {
        this.data = [];
        this.headers = [];
    }

    // Load CSV data from file
    async loadCSV(filename = 'samples_retrieved_new.csv') {
        try {
            const response = await fetch(filename);
            const text = await response.text();
            return this.parseCSV(text);
        } catch (error) {
            console.error('Error loading CSV:', error);
            return null;
        }
    }

    // Parse CSV text into structured data
    parseCSV(text) {
        const lines = text.split('\n').filter(line => line.trim());
        if (lines.length === 0) return null;

        // Extract headers - handle the first column properly
        const headerLine = this.parseCSVLine(lines[0]);
        // Check if first column is an index column (empty or numeric)
        if (headerLine[0] === '' || headerLine[0] === 'Unnamed: 0' || !isNaN(parseInt(headerLine[0]))) {
            this.headers = headerLine.slice(1); // Skip first empty/index column
        } else {
            this.headers = headerLine; // Use all columns
        }

        // Parse data rows
        this.data = [];
        const hasIndexColumn = headerLine[0] === '' || headerLine[0] === 'Unnamed: 0' || !isNaN(parseInt(headerLine[0]));

        for (let i = 1; i < lines.length && i < 2000; i++) { // Limit for performance with large files
            const values = this.parseCSVLine(lines[i]);
            if (values && values.length > 1) {
                const row = {};
                // Determine starting index based on whether we have an index column
                const startIdx = hasIndexColumn ? 1 : 0;
                const headerOffset = hasIndexColumn ? 1 : 0;

                for (let j = startIdx; j < values.length && j-headerOffset < this.headers.length; j++) {
                    const header = this.headers[j - headerOffset];
                    let value = values[j] || '';

                    // Type conversion
                    value = this.convertValue(header, value);
                    row[header] = value;
                }
                
                // Only add rows that have meaningful data
                if (row.nct_id && row.nct_id.trim() !== '') {
                    this.data.push(row);
                }
            }
        }
        
        console.log(`Parsed ${this.data.length} valid trials from CSV`);
        return this.data;
    }

    // Parse a single CSV line handling quoted values properly
    parseCSVLine(line) {
        const result = [];
        let current = '';
        let inQuotes = false;
        let i = 0;
        
        while (i < line.length) {
            const char = line[i];
            
            if (char === '"') {
                if (inQuotes && line[i + 1] === '"') {
                    // Handle escaped quotes
                    current += '"';
                    i += 2;
                } else {
                    // Toggle quote state
                    inQuotes = !inQuotes;
                    i++;
                }
            } else if (char === ',' && !inQuotes) {
                result.push(current.trim());
                current = '';
                i++;
            } else {
                current += char;
                i++;
            }
        }
        
        result.push(current.trim()); // Add the last field
        return result;
    }

    // Convert values based on column type
    convertValue(header, value) {
        if (!value || value === '' || value === 'null' || value === 'NULL') return null;

        // Numeric fields
        if (['enrollment', 'facility_count', 'number_of_arms', 'number_of_groups'].includes(header)) {
            const num = parseFloat(value);
            return isNaN(num) || num <= 0 ? null : num;
        }

        // Date fields
        if (header.includes('_date')) {
            return value === '' ? null : value;
        }

        // Boolean fields
        if (header === 'healthy_volunteers') {
            return value.toLowerCase() === 'true';
        }

        return value;
    }

    // Get unique values for a specific column
    getUniqueValues(columnName) {
        if (!this.data || this.data.length === 0) return [];
        
        const values = new Set();
        this.data.forEach(row => {
            const value = row[columnName];
            if (value && value !== '') {
                // Handle pipe or semicolon-separated values (like conditions, interventions)
                if (typeof value === 'string' && value.includes('|')) {
                    value.split('|').forEach(v => values.add(v.trim()));
                } else if (typeof value === 'string' && value.includes('；')) {
                    value.split('；').forEach(v => values.add(v.trim()));
                } else if (typeof value === 'string' && value.includes(';')) {
                    value.split(';').forEach(v => values.add(v.trim()));
                } else {
                    values.add(value);
                }
            }
        });
        
        return Array.from(values).sort();
    }

    // Get data filtered by criteria
    filter(criteria) {
        if (!this.data) return [];
        
        return this.data.filter(row => {
            return Object.keys(criteria).every(key => {
                const filterValue = criteria[key];
                const rowValue = row[key];
                
                if (!filterValue || filterValue === '') return true;
                if (!rowValue) return false;
                
                // Handle string contains for multi-value fields
                if (typeof rowValue === 'string' && (rowValue.includes('|') || rowValue.includes('；') || rowValue.includes(';'))) {
                    return rowValue.toLowerCase().includes(filterValue.toLowerCase());
                }
                
                return String(rowValue).toLowerCase().includes(String(filterValue).toLowerCase());
            });
        });
    }

    // Calculate statistics from the data
    calculateStats(data = null) {
        const workingData = data || this.data;
        if (!workingData || workingData.length === 0) {
            return {
                totalTrials: 0,
                activeTrials: 0,
                totalEnrollment: 0,
                uniqueSponsors: 0,
                trialsWithEnrollment: 0
            };
        }

        const activeStatuses = ['RECRUITING', 'NOT_YET_RECRUITING', 'ACTIVE_NOT_RECRUITING'];
        const activeTrials = workingData.filter(trial => 
            activeStatuses.includes(trial.overall_status) ||
            trial.overall_status === 'ENROLLING_BY_INVITATION'
        ).length;

        let totalEnrollment = 0;
        let trialsWithEnrollment = 0;
        
        workingData.forEach(trial => {
            const enrollment = trial.enrollment;
            // Check if enrollment is a valid number and > 0
            if (enrollment && !isNaN(enrollment) && enrollment > 0) {
                totalEnrollment += enrollment;
                trialsWithEnrollment++;
            }
        });

        const uniqueSponsors = new Set(workingData
            .map(trial => trial.lead_sponsor)
            .filter(sponsor => sponsor && sponsor.trim() !== '')
        ).size;

        return {
            totalTrials: workingData.length,
            activeTrials,
            totalEnrollment,
            uniqueSponsors,
            trialsWithEnrollment
        };
    }

    // Group data by a specific column
    groupBy(columnName, data = null) {
        const workingData = data || this.data;
        if (!workingData) return {};

        const groups = {};
        workingData.forEach(row => {
            const value = row[columnName];
            if (value && value !== '') {
                // Handle pipe or semicolon-separated values
                if (typeof value === 'string' && (value.includes('|') || value.includes('；') || value.includes(';'))) {
                    let separator = '|';
                    if (value.includes('；')) separator = '；';
                    else if (value.includes(';')) separator = ';';

                    value.split(separator).forEach(v => {
                        const trimmed = v.trim();
                        if (trimmed) {
                            groups[trimmed] = (groups[trimmed] || 0) + 1;
                        }
                    });
                } else {
                    groups[value] = (groups[value] || 0) + 1;
                }
            }
        });
        
        return groups;
    }

    // Get top N items by count
    getTopN(columnName, n = 10, data = null) {
        const groups = this.groupBy(columnName, data);
        return Object.entries(groups)
            .sort(([,a], [,b]) => b - a)
            .slice(0, n)
            .reduce((obj, [key, val]) => {
                obj[key] = val;
                return obj;
            }, {});
    }

    // Map CSV data to the format expected by existing charts
    mapToChartFormat() {
        if (!this.data) return [];

        return this.data.map(row => ({
            id: row.nct_id || '',
            title: row.brief_title || row.official_title || '',
            phase: this.normalizePhase(row.phase),
            status: this.normalizeStatus(row.overall_status),
            drug: this.extractDrug(row.interventions),
            drugType: this.categorizeDrugType(row.interventions),
            sponsor: row.lead_sponsor || '',
            disease: row.conditions || '',
            targetEnrollment: row.enrollment || 0,
            currentEnrollment: row.enrollment || 0, // CSV doesn't have separate current enrollment
            studyType: row.study_type || ''
        }));
    }

    // Helper functions for data normalization
    normalizePhase(phase) {
        if (!phase || phase === '') return 'Not Applicable';
        
        const phaseMap = {
            'PHASE1': 'Phase I',
            'PHASE2': 'Phase II', 
            'PHASE3': 'Phase III',
            'PHASE4': 'Phase IV',
            'EARLY_PHASE1': 'Phase I',
            'N/A': 'Not Applicable'
        };
        
        return phaseMap[phase] || phase;
    }

    normalizeStatus(status) {
        if (!status) return 'Unknown';
        
        const statusMap = {
            'RECRUITING': 'Recruiting',
            'NOT_YET_RECRUITING': 'Not Yet Recruiting',
            'ACTIVE_NOT_RECRUITING': 'Active, Not Recruiting',
            'COMPLETED': 'Completed',
            'TERMINATED': 'Terminated',
            'WITHDRAWN': 'Withdrawn',
            'SUSPENDED': 'Suspended',
            'ENROLLING_BY_INVITATION': 'Enrolling by Invitation'
        };
        
        return statusMap[status] || status;
    }

    extractDrug(interventions) {
        if (!interventions) return 'Not Specified';
        
        // Try to extract drug names from intervention text
        const drugNames = interventions.split('|')[0] || interventions.split('；')[0] || interventions.split(';')[0] || interventions;
        return drugNames.trim() || 'Not Specified';
    }

    categorizeDrugType(interventions) {
        if (!interventions) return 'Other';
        
        const intervention = interventions.toLowerCase();
        
        if (intervention.includes('adc') || intervention.includes('antibody-drug conjugate')) {
            return 'ADC';
        } else if (intervention.includes('car-t') || intervention.includes('car t')) {
            return 'CAR-T';
        } else if (intervention.includes('monoclonal antibody') || intervention.includes('antibody')) {
            return 'Monoclonal Antibody';
        } else if (intervention.includes('bispecific')) {
            return 'Bispecific Antibody';
        } else if (intervention.includes('diagnostic') || intervention.includes('imaging')) {
            return 'Diagnostic';
        } else if (intervention.includes('drug') || intervention.includes('compound')) {
            return 'Small Molecule';
        }
        
        return 'Other';
    }
}

// Global instance
window.csvLoader = new CSVLoader();