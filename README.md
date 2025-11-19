# Spotify Account Data Loader

Load your complete Spotify account data export into a PostgreSQL database for analysis and exploration.

## What This Does

This tool loads data from Spotify's **account data export** (not the API) into a local PostgreSQL database. This includes:

- **Complete streaming history** (all your listening since you joined Spotify)
  - Music, podcasts, and audiobooks
  - Timestamps and duration
- **All your playlists** with full track listings
- **Your library** (saved tracks, albums, artists, shows)
- **Search history**
- **User data** (account info, preferences)
- **Following** (artists and users you follow)
- **Wrapped data** (annual summaries)
- **Other metadata** (inferences, payments, identity, etc.)

## Prerequisites

- Python 3.8 or higher
- Docker and Docker Compose
- Your Spotify account data export

## Getting Your Spotify Data

1. Go to [Spotify Account Privacy Settings](https://www.spotify.com/account/privacy/)
2. Scroll down to "Download your data"
3. Select "Account data" (not "Extended streaming history" unless you want even more data)
4. Click "Request"
5. Wait for Spotify to email you (usually takes a few days)
6. Download and extract the ZIP file

## Setup Instructions

### 1. Install Docker

If you don't have Docker installed:

**macOS:**
```bash
brew install --cask docker
```
Then open Docker Desktop from your Applications folder.

**Linux:**
```bash
# Ubuntu/Debian
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# Add your user to docker group
sudo usermod -aG docker $USER
newgrp docker
```

**Windows:**
Download and install [Docker Desktop for Windows](https://www.docker.com/products/docker-desktop/)

### 2. Set Up the Database

Copy the environment example file:
```bash
cp .env.example .env
```

You can keep the default database settings or customize them in `.env`.

Start the PostgreSQL database:
```bash
docker-compose up -d
```

This will:
- Create a PostgreSQL 16 container
- Create the `spotify_account_data` database
- Run the schema creation script automatically
- Expose the database on port 5432

Verify the database is running:
```bash
docker-compose ps
```

### 3. Install Python Dependencies

Create a virtual environment and install dependencies:

```bash
# Create virtual environment
python3 -m venv venv

# Activate virtual environment
# On macOS/Linux:
source venv/bin/activate
# On Windows:
# venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 4. Load Your Data

You can specify your data directory in three ways (in order of priority):

**Option 1: Command-line argument**
```bash
python load_account_data.py "/path/to/your/Spotify Account Data"
```

**Option 2: Environment variable**
```bash
# Add to your .env file:
echo 'SPOTIFY_DATA_DIR=/path/to/your/Spotify Account Data' >> .env

# Then run without arguments:
python load_account_data.py
```

**Option 3: Use the default location**
If your data is in `../Spotify Account Data` (relative to the script), just run:
```bash
python load_account_data.py
```

The script will:
- Connect to the PostgreSQL database
- Load all JSON files from your Spotify export
- Display progress for each data type
- Show summary statistics when complete

**Expected output:**
```
======================================================================
               SPOTIFY ACCOUNT DATA LOADER
======================================================================

============================================================
Loading streaming history...
============================================================

Found 2 music streaming history files
  Loaded 5,432 records from StreamingHistory_music_0.json
  Loaded 3,210 records from StreamingHistory_music_1.json

Found 1 podcast streaming history files
  Loaded 1,234 records from StreamingHistory_podcast_0.json

Total streaming history records loaded: 9,876

============================================================
Loading playlists...
============================================================

Found 9 playlist files
  Loaded 3 playlists from Playlist1.json
  ...

Total playlists loaded: 27
Total playlist items loaded: 3,456

... [more output]

======================================================================
                    LOADING COMPLETE!
======================================================================
```

## Querying Your Data

Once loaded, you can query your data using any PostgreSQL client or `psql`:

```bash
# Connect using psql (via Docker)
docker exec -it spotify-account-postgres psql -U spotify_user -d spotify_account_data
```

### Example Queries

**Top 10 most played artists:**
```sql
SELECT
  artist_name,
  COUNT(*) as play_count,
  SUM(ms_played)/1000/60/60 as hours_listened
FROM streaming_history
WHERE artist_name IS NOT NULL
GROUP BY artist_name
ORDER BY play_count DESC
LIMIT 10;
```

**Listening by time of day:**
```sql
SELECT
  EXTRACT(HOUR FROM end_time) as hour,
  COUNT(*) as plays,
  SUM(ms_played)/1000/60 as minutes
FROM streaming_history
GROUP BY hour
ORDER BY hour;
```

**Listening by day of week:**
```sql
SELECT
  TO_CHAR(end_time, 'Day') as day_of_week,
  COUNT(*) as plays,
  SUM(ms_played)/1000/60/60 as hours
FROM streaming_history
GROUP BY day_of_week, EXTRACT(DOW FROM end_time)
ORDER BY EXTRACT(DOW FROM end_time);
```

**Total listening time:**
```sql
SELECT
  SUM(ms_played)/1000/60/60 as total_hours,
  COUNT(*) as total_plays,
  COUNT(DISTINCT artist_name) as unique_artists
FROM streaming_history;
```

**Most listened to songs:**
```sql
SELECT
  track_name,
  artist_name,
  COUNT(*) as play_count,
  SUM(ms_played)/1000/60 as total_minutes
FROM streaming_history
WHERE track_name IS NOT NULL
GROUP BY track_name, artist_name
ORDER BY play_count DESC
LIMIT 20;
```

**Listening trends over time:**
```sql
SELECT
  DATE_TRUNC('month', end_time) as month,
  COUNT(*) as plays,
  SUM(ms_played)/1000/60/60 as hours,
  COUNT(DISTINCT artist_name) as unique_artists
FROM streaming_history
GROUP BY month
ORDER BY month;
```

**Your biggest playlists:**
```sql
SELECT
  p.name,
  COUNT(pi.id) as track_count,
  p.last_modified_date
FROM playlists p
JOIN playlist_items pi ON p.id = pi.playlist_id
GROUP BY p.id, p.name, p.last_modified_date
ORDER BY track_count DESC
LIMIT 10;
```

**Most searched terms:**
```sql
SELECT
  search_query,
  COUNT(*) as search_count,
  MAX(search_time) as last_searched
FROM search_queries
WHERE search_query IS NOT NULL AND LENGTH(search_query) > 2
GROUP BY search_query
ORDER BY search_count DESC
LIMIT 20;
```

**Listening by content type:**
```sql
SELECT
  content_type,
  COUNT(*) as plays,
  SUM(ms_played)/1000/60/60 as hours
FROM streaming_history
GROUP BY content_type
ORDER BY hours DESC;
```

## Database Schema

The database contains the following main tables:

### Core Tables
- **streaming_history**: All your listening history with timestamps
- **playlists**: Your playlists metadata
- **playlist_items**: Tracks in each playlist
- **library_tracks**: Saved tracks
- **library_albums**: Saved albums
- **library_artists**: Followed artists
- **library_shows**: Saved podcast shows

### User & Activity Tables
- **user_data**: Your account information
- **search_queries**: Your search history
- **following**: Artists and users you follow

### Metadata Tables
- **identity**: Identity information
- **inferences**: Spotify's inferences about your preferences
- **wrapped_data**: Annual Wrapped summaries
- **marquee_interactions**: Promotional interactions
- **payments**: Payment history
- **podcast_interactions**: Podcast-specific interactions
- **user_prompts**: User prompt interactions
- **sound_capsule**: Sound capsule data

## Data Privacy

All data is stored locally on your machine. The script:
- Only reads from your local Spotify data export
- Only writes to your local PostgreSQL database
- Does not send any data to external services

## Maintenance

### Stop the database
```bash
docker-compose down
```

### Stop and remove all data
```bash
docker-compose down -v
```

This will delete the database volume and all stored data.

### View database logs
```bash
docker-compose logs -f postgres
```

### Backup your data
```bash
docker exec spotify-account-postgres pg_dump -U spotify_user spotify_account_data > backup.sql
```

### Restore from backup
```bash
cat backup.sql | docker exec -i spotify-account-postgres psql -U spotify_user -d spotify_account_data
```

## Troubleshooting

### Port 5432 already in use

If you have another PostgreSQL instance running, change the port in `docker-compose.yml`:

```yaml
ports:
  - "5433:5432"  # Use 5433 on your host instead
```

Then update your `.env` file:
```
DB_PORT=5433
```

### Database connection errors

Check if the database is running:
```bash
docker-compose ps
```

Check the database logs:
```bash
docker-compose logs postgres
```

### "Data directory does not exist" error

Make sure you're pointing to the correct directory containing your Spotify data export:

```bash
python load_account_data.py "/correct/path/to/Spotify Account Data"
```

### JSON parsing errors

If you get JSON parsing errors for specific files, the file might be corrupted or in an unexpected format. The script will skip files that can't be loaded and continue with the rest.

## Re-loading Data

If you run the script multiple times:
- Streaming history records are deduplicated (won't create duplicates)
- Library items are deduplicated by URI
- Playlists will be added again (duplicates possible - clear the tables first if needed)

To clear all data and reload:

```bash
# Connect to database
docker exec -it spotify-account-postgres psql -U spotify_user -d spotify_account_data

# Drop all tables
DROP SCHEMA public CASCADE;
CREATE SCHEMA public;

# Exit psql
\q

# Restart the container to recreate the schema
docker-compose restart

# Wait a few seconds, then reload
python load_account_data.py
```

## Advanced Usage

### Custom database configuration

Edit the `.env` file to change database settings:

```bash
DB_HOST=localhost
DB_PORT=5432
DB_NAME=my_custom_db_name
DB_USER=my_user
DB_PASSWORD=my_secure_password
```

Make sure to update `docker-compose.yml` environment variables to match.

### Using an existing PostgreSQL instance

If you already have PostgreSQL running (not via Docker):

1. Create the database:
   ```sql
   CREATE DATABASE spotify_account_data;
   ```

2. Run the schema:
   ```bash
   psql -U your_user -d spotify_account_data -f schema.sql
   ```

3. Update `.env` with your PostgreSQL credentials

4. Run the loader:
   ```bash
   python load_account_data.py
   ```

## License

This is a personal project for loading your own Spotify data. Use it in accordance with Spotify's Terms of Service.
