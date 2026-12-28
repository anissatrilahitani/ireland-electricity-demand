CREATE OR REPLACE TABLE raw_demand AS
SELECT * FROM read_csv_auto('data/raw/eirgrid_demand.csv', header = true);

CREATE OR REPLACE TABLE raw_wind AS
SELECT * FROM read_csv_auto('data/raw/eirgrid_wind.csv', header = true);

CREATE OR REPLACE TABLE raw_solar AS
SELECT * FROM read_csv_auto('data/raw/eirgrid_solar.csv', header = true);

CREATE OR REPLACE TABLE raw_weather AS
SELECT * FROM read_csv(
    'data/raw/dublin_airport_hourly.csv',
    header = false,
    skip = 42,
    columns = {
        'date': 'VARCHAR',
        'rain_ind': 'VARCHAR',
        'rain': 'VARCHAR',
        'temp_ind': 'VARCHAR',
        'temp': 'VARCHAR',
        'wetb_ind': 'VARCHAR',
        'wetb': 'VARCHAR',
        'dewpt': 'VARCHAR',
        'vappr': 'VARCHAR',
        'rhum': 'VARCHAR',
        'msl': 'VARCHAR',
        'wdsp_ind': 'VARCHAR',
        'wdsp': 'VARCHAR',
        'wddir_ind': 'VARCHAR',
        'wddir': 'VARCHAR',
        'ww': 'VARCHAR',
        'w': 'VARCHAR',
        'sun': 'VARCHAR',
        'vis': 'VARCHAR',
        'clht': 'VARCHAR',
        'clamt': 'VARCHAR'
    },
    ignore_errors = true
);
