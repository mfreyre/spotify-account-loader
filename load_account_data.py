#!/usr/bin/env python3
"""
Spotify Account Data Loader

This script loads data from Spotify's account data export (JSON files)
into a PostgreSQL database for analysis.
"""

import os
import sys
import json
import glob
import csv
from datetime import datetime
from typing import List, Dict, Any, Optional
from pathlib import Path
from dotenv import load_dotenv
import psycopg2
from psycopg2.extras import execute_values
from psycopg2.extensions import connection as PgConnection

# Load environment variables
load_dotenv()


class SpotifyAccountDataLoader:
    """Loads Spotify account data from JSON files into PostgreSQL"""

    def __init__(self, data_directory: str):
        """
        Initialize the loader

        Args:
            data_directory: Path to the directory containing Spotify account data JSON files
        """
        self.data_dir = Path(data_directory)
        if not self.data_dir.exists():
            raise ValueError(f"Data directory does not exist: {data_directory}")

        self.conn = self._create_db_connection()
        print(f"Connected to database successfully")
        print(f"Data directory: {self.data_dir}")

    def _create_db_connection(self) -> PgConnection:
        """Create and return PostgreSQL database connection"""
        return psycopg2.connect(
            host=os.getenv("DB_HOST", "localhost"),
            port=os.getenv("DB_PORT", "5432"),
            database=os.getenv("DB_NAME", "spotify_account_data"),
            user=os.getenv("DB_USER", "spotify_user"),
            password=os.getenv("DB_PASSWORD", "spotify_password"),
        )

    def load_streaming_history(self) -> int:
        """Load all streaming history files (music, podcasts, audiobooks)"""
        print("\n" + "=" * 60)
        print("Loading streaming history...")
        print("=" * 60)

        total_records = 0

        # Load music streaming history
        music_files = list(self.data_dir.glob("StreamingHistory_music_*.json"))
        print(f"\nFound {len(music_files)} music streaming history files")

        for file_path in music_files:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                records = self._insert_streaming_history(data, 'music')
                total_records += records
                print(f"  Loaded {records:,} records from {file_path.name}")

        # Load podcast streaming history
        podcast_files = list(self.data_dir.glob("StreamingHistory_podcast_*.json"))
        print(f"\nFound {len(podcast_files)} podcast streaming history files")

        for file_path in podcast_files:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                records = self._insert_streaming_history(data, 'podcast')
                total_records += records
                print(f"  Loaded {records:,} records from {file_path.name}")

        # Load audiobook streaming history
        audiobook_files = list(self.data_dir.glob("StreamingHistory_audiobook_*.json"))
        print(f"\nFound {len(audiobook_files)} audiobook streaming history files")

        for file_path in audiobook_files:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                records = self._insert_streaming_history(data, 'audiobook')
                total_records += records
                print(f"  Loaded {records:,} records from {file_path.name}")

        print(f"\nTotal streaming history records loaded: {total_records:,}")
        return total_records

    def _insert_streaming_history(self, data: List[Dict], content_type: str) -> int:
        """Insert streaming history records"""
        if not data:
            return 0

        records = []
        for item in data:
            # Parse the timestamp (format: "2024-11-17 03:03")
            end_time = datetime.strptime(item['endTime'], "%Y-%m-%d %H:%M")

            records.append((
                end_time,
                item.get('artistName'),
                item.get('trackName'),
                item.get('msPlayed', 0),
                content_type
            ))

        with self.conn.cursor() as cur:
            execute_values(
                cur,
                """
                INSERT INTO streaming_history (end_time, artist_name, track_name, ms_played, content_type)
                VALUES %s
                ON CONFLICT DO NOTHING
                """,
                records
            )
        self.conn.commit()
        return len(records)

    def load_playlists(self) -> int:
        """Load all playlist files"""
        print("\n" + "=" * 60)
        print("Loading playlists...")
        print("=" * 60)

        playlist_files = list(self.data_dir.glob("Playlist*.json"))
        print(f"\nFound {len(playlist_files)} playlist files")

        total_playlists = 0
        total_items = 0

        for file_path in playlist_files:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

                # Handle both formats: {"playlists": [...]} or [...]
                playlists = data.get('playlists', data) if isinstance(data, dict) else data

                for playlist in playlists:
                    playlist_id = self._insert_playlist(playlist)
                    items_count = self._insert_playlist_items(playlist_id, playlist.get('items', []))
                    total_items += items_count
                    total_playlists += 1

                print(f"  Loaded {len(playlists):,} playlists from {file_path.name}")

        print(f"\nTotal playlists loaded: {total_playlists:,}")
        print(f"Total playlist items loaded: {total_items:,}")
        return total_playlists

    def _insert_playlist(self, playlist: Dict) -> int:
        """Insert a playlist and return its ID"""
        # Parse date if present
        last_modified = None
        if playlist.get('lastModifiedDate'):
            try:
                last_modified = datetime.strptime(playlist['lastModifiedDate'], "%Y-%m-%d").date()
            except:
                pass

        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO playlists (name, last_modified_date)
                VALUES (%s, %s)
                RETURNING id
                """,
                (playlist.get('name'), last_modified)
            )
            playlist_id = cur.fetchone()[0]
        self.conn.commit()
        return playlist_id

    def _insert_playlist_items(self, playlist_id: int, items: List[Dict]) -> int:
        """Insert playlist items"""
        if not items:
            return 0

        records = []
        for item in items:
            # Parse added date
            added_date = None
            if item.get('addedDate'):
                try:
                    added_date = datetime.strptime(item['addedDate'], "%Y-%m-%d").date()
                except:
                    pass

            # Determine item type and extract data
            item_type = None
            track_name = None
            artist_name = None
            album_name = None
            track_uri = None

            if item.get('track'):
                item_type = 'track'
                track = item['track']
                track_name = track.get('trackName')
                artist_name = track.get('artistName')
                album_name = track.get('albumName')
                track_uri = track.get('trackUri')
            elif item.get('episode'):
                item_type = 'episode'
                episode = item['episode']
                track_name = episode.get('episodeName')
                artist_name = episode.get('showName')
                track_uri = episode.get('episodeUri')
            elif item.get('localTrack'):
                item_type = 'local_track'
                track = item['localTrack']
                track_name = track.get('trackName')
                artist_name = track.get('artistName')
            elif item.get('audiobook'):
                item_type = 'audiobook'
                audiobook = item['audiobook']
                track_name = audiobook.get('name')
                artist_name = audiobook.get('author')
                track_uri = audiobook.get('uri')

            records.append((
                playlist_id,
                track_name,
                artist_name,
                album_name,
                track_uri,
                item_type,
                added_date
            ))

        with self.conn.cursor() as cur:
            execute_values(
                cur,
                """
                INSERT INTO playlist_items (playlist_id, track_name, artist_name, album_name, track_uri, item_type, added_date)
                VALUES %s
                """,
                records
            )
        self.conn.commit()
        return len(records)

    def load_library(self) -> Dict[str, int]:
        """Load library data (tracks, albums, artists, shows)"""
        print("\n" + "=" * 60)
        print("Loading library...")
        print("=" * 60)

        counts = {
            'tracks': 0,
            'albums': 0,
            'artists': 0,
            'shows': 0
        }

        library_file = self.data_dir / "YourLibrary.json"
        if not library_file.exists():
            print("YourLibrary.json not found, skipping...")
            return counts

        with open(library_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # Load tracks
        if data.get('tracks'):
            tracks = data['tracks']
            records = [(t.get('artist'), t.get('album'), t.get('track'), t.get('uri')) for t in tracks]
            with self.conn.cursor() as cur:
                execute_values(
                    cur,
                    """
                    INSERT INTO library_tracks (artist, album, track, uri)
                    VALUES %s
                    ON CONFLICT (uri) DO NOTHING
                    """,
                    records
                )
            self.conn.commit()
            counts['tracks'] = len(tracks)
            print(f"  Loaded {counts['tracks']:,} library tracks")

        # Load albums
        if data.get('albums'):
            albums = data['albums']
            records = [(a.get('artist'), a.get('album'), a.get('uri')) for a in albums]
            with self.conn.cursor() as cur:
                execute_values(
                    cur,
                    """
                    INSERT INTO library_albums (artist, album, uri)
                    VALUES %s
                    ON CONFLICT (uri) DO NOTHING
                    """,
                    records
                )
            self.conn.commit()
            counts['albums'] = len(albums)
            print(f"  Loaded {counts['albums']:,} library albums")

        # Load shows (podcasts)
        if data.get('shows'):
            shows = data['shows']
            records = [(s.get('name'), s.get('publisher'), s.get('uri')) for s in shows]
            with self.conn.cursor() as cur:
                execute_values(
                    cur,
                    """
                    INSERT INTO library_shows (name, publisher, uri)
                    VALUES %s
                    ON CONFLICT (uri) DO NOTHING
                    """,
                    records
                )
            self.conn.commit()
            counts['shows'] = len(shows)
            print(f"  Loaded {counts['shows']:,} library shows")

        # Load artists
        if data.get('artists'):
            artists = data['artists']
            records = [(a.get('name'), a.get('uri')) for a in artists]
            with self.conn.cursor() as cur:
                execute_values(
                    cur,
                    """
                    INSERT INTO library_artists (name, uri)
                    VALUES %s
                    ON CONFLICT (uri) DO NOTHING
                    """,
                    records
                )
            self.conn.commit()
            counts['artists'] = len(artists)
            print(f"  Loaded {counts['artists']:,} library artists")

        return counts

    def load_user_data(self) -> bool:
        """Load user data"""
        print("\n" + "=" * 60)
        print("Loading user data...")
        print("=" * 60)

        userdata_file = self.data_dir / "Userdata.json"
        if not userdata_file.exists():
            print("Userdata.json not found, skipping...")
            return False

        with open(userdata_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # Parse dates
        birthdate = None
        if data.get('birthdate'):
            try:
                birthdate = datetime.strptime(data['birthdate'], "%Y-%m-%d").date()
            except:
                pass

        creation_time = None
        if data.get('creationTime'):
            try:
                creation_time = datetime.strptime(data['creationTime'], "%Y-%m-%d").date()
            except:
                pass

        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO user_data (
                    username, email, country, created_from_facebook, facebook_uid,
                    birthdate, gender, postal_code, mobile_number, mobile_operator,
                    mobile_brand, creation_time
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    data.get('username'),
                    data.get('email'),
                    data.get('country'),
                    data.get('createdFromFacebook'),
                    data.get('facebookUid'),
                    birthdate,
                    data.get('gender'),
                    data.get('postalCode'),
                    data.get('mobileNumber'),
                    data.get('mobileOperator'),
                    data.get('mobileBrand'),
                    creation_time
                )
            )
        self.conn.commit()
        print("  User data loaded successfully")
        return True

    def load_search_queries(self) -> int:
        """Load search queries"""
        print("\n" + "=" * 60)
        print("Loading search queries...")
        print("=" * 60)

        search_file = self.data_dir / "SearchQueries.json"
        if not search_file.exists():
            print("SearchQueries.json not found, skipping...")
            return 0

        with open(search_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

        records = []
        for item in data:
            # Parse timestamp (ISO format: "2025-08-27T23:40:06.705Z[UTC]")
            search_time_str = item.get('searchTime', '')
            # Remove the timezone part for parsing
            search_time_str = search_time_str.split('[')[0]
            try:
                search_time = datetime.strptime(search_time_str, "%Y-%m-%dT%H:%M:%S.%fZ")
            except:
                try:
                    search_time = datetime.strptime(search_time_str, "%Y-%m-%dT%H:%M:%SZ")
                except:
                    continue

            records.append((
                item.get('platform'),
                search_time,
                item.get('searchQuery'),
                item.get('searchInteractionURIs', [])
            ))

        if records:
            with self.conn.cursor() as cur:
                execute_values(
                    cur,
                    """
                    INSERT INTO search_queries (platform, search_time, search_query, search_interaction_uris)
                    VALUES %s
                    """,
                    records
                )
            self.conn.commit()

        print(f"  Loaded {len(records):,} search queries")
        return len(records)

    def load_extended_streaming_history(self) -> int:
        """Load extended streaming history from Streaming_History_Audio_*.json files"""
        print("\n" + "=" * 60)
        print("Loading extended streaming history...")
        print("=" * 60)

        # Find all streaming history JSON files
        audio_files = list(self.data_dir.glob("Streaming_History_Audio_*.json"))

        if not audio_files:
            print("No extended streaming history files found, skipping...")
            print("Expected files named like: Streaming_History_Audio_2023_0.json")
            return 0

        print(f"\nFound {len(audio_files)} extended streaming history file(s)")

        total_entries = 0

        for json_file in sorted(audio_files):
            print(f"  Processing {json_file.name}...")

            with open(json_file, 'r', encoding='utf-8') as f:
                history_data = json.load(f)

            if not history_data:
                continue

            records = []
            for entry in history_data:
                # Parse timestamp
                ts = datetime.strptime(entry["ts"], "%Y-%m-%dT%H:%M:%SZ")

                records.append((
                    ts,
                    entry.get("username"),
                    entry.get("platform"),
                    entry.get("ms_played"),
                    entry.get("conn_country"),
                    entry.get("ip_addr_decrypted"),
                    entry.get("user_agent_decrypted"),
                    entry.get("master_metadata_track_name"),
                    entry.get("master_metadata_album_artist_name"),
                    entry.get("master_metadata_album_album_name"),
                    entry.get("spotify_track_uri"),
                    entry.get("episode_name"),
                    entry.get("episode_show_name"),
                    entry.get("spotify_episode_uri"),
                    entry.get("reason_start"),
                    entry.get("reason_end"),
                    entry.get("shuffle"),
                    entry.get("skipped"),
                    entry.get("offline"),
                    entry.get("offline_timestamp"),
                    entry.get("incognito_mode"),
                ))

            # Batch insert records
            if records:
                with self.conn.cursor() as cur:
                    execute_values(
                        cur,
                        """
                        INSERT INTO extended_streaming_history (
                            ts, username, platform, ms_played, conn_country,
                            ip_addr_decrypted, user_agent_decrypted,
                            master_metadata_track_name, master_metadata_album_artist_name,
                            master_metadata_album_album_name, spotify_track_uri,
                            episode_name, episode_show_name, spotify_episode_uri,
                            reason_start, reason_end, shuffle, skipped, offline,
                            offline_timestamp, incognito_mode
                        )
                        VALUES %s
                        ON CONFLICT (ts, username, spotify_track_uri, ms_played) DO NOTHING
                        """,
                        records
                    )
                self.conn.commit()
                total_entries += len(records)
                print(f"    Loaded {len(records):,} entries from {json_file.name}")

        print(f"\nTotal extended streaming history entries loaded: {total_entries:,}")
        return total_entries

    def load_podcast_interactions(self) -> int:
        """Load podcast interactions (rated shows)"""
        print("\n" + "=" * 60)
        print("Loading podcast interactions...")
        print("=" * 60)

        podcast_file = self.data_dir / "PodcastInteractivityRatedShow.json"
        if not podcast_file.exists():
            print("PodcastInteractivityRatedShow.json not found, skipping...")
            return 0

        with open(podcast_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

        rated_shows = data.get('ratedShows', [])
        if not rated_shows:
            print("No rated shows found")
            return 0

        records = []
        for show in rated_shows:
            # Parse timestamp
            rated_at = None
            if show.get('ratedAt'):
                try:
                    rated_at = datetime.strptime(show['ratedAt'], "%Y-%m-%dT%H:%M:%S.%fZ")
                except:
                    try:
                        rated_at = datetime.strptime(show['ratedAt'], "%Y-%m-%dT%H:%M:%SZ")
                    except:
                        pass

            records.append((
                show.get('showName'),
                show.get('rating'),
                rated_at
            ))

        if records:
            with self.conn.cursor() as cur:
                execute_values(
                    cur,
                    """
                    INSERT INTO podcast_interactions (show_name, rating, rated_at)
                    VALUES %s
                    ON CONFLICT (show_name, rated_at) DO UPDATE SET
                        rating = EXCLUDED.rating
                    """,
                    records
                )
            self.conn.commit()

        print(f"  Loaded {len(records):,} rated shows")
        return len(records)

    def load_following(self) -> int:
        """Load following data"""
        print("\n" + "=" * 60)
        print("Loading following data...")
        print("=" * 60)

        follow_file = self.data_dir / "Follow.json"
        if not follow_file.exists():
            print("Follow.json not found, skipping...")
            return 0

        with open(follow_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

        records = []

        # Handle the actual Follow.json structure
        if isinstance(data, dict):
            # Load users you're following
            if data.get('userIsFollowing'):
                for username in data['userIsFollowing']:
                    # Use username as URI since we don't have actual URIs
                    records.append((f"user:{username}", username))

            # Optionally load users following you (commented out by default)
            # if data.get('userIsFollowedBy'):
            #     for username in data['userIsFollowedBy']:
            #         records.append((f"follower:{username}", username))
        elif isinstance(data, list):
            # Fallback for simple list format
            for item in data:
                if isinstance(item, dict):
                    records.append((item.get('uri'), item.get('username')))
                else:
                    records.append((f"user:{item}", item))

        if records:
            with self.conn.cursor() as cur:
                execute_values(
                    cur,
                    """
                    INSERT INTO following (uri, username)
                    VALUES %s
                    ON CONFLICT (uri) DO NOTHING
                    """,
                    records
                )
            self.conn.commit()

        print(f"  Loaded {len(records):,} users you're following")
        return len(records)

    def load_json_file(self, filename: str, table: str) -> bool:
        """Generic loader for JSON files to store as JSONB"""
        print(f"\nLoading {filename}...")

        file_path = self.data_dir / filename
        if not file_path.exists():
            print(f"  {filename} not found, skipping...")
            return False

        # Read and parse JSON, handling malformed files
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            # Try to parse as-is first
            try:
                data = json.loads(content)
            except json.JSONDecodeError:
                # If it fails, try wrapping in array (for files like UserPrompts.json)
                try:
                    data = json.loads(f"[{content}]")
                except json.JSONDecodeError:
                    print(f"  Warning: Could not parse {filename}, skipping...")
                    return False

        # Map table names to their JSONB column names
        column_map = {
            'inferences': 'inference_data',
            'payments': 'payment_data',
            'marquee_interactions': 'interaction_data',
            'user_prompts': 'prompt_data',
            'sound_capsule': 'capsule_data',
            'podcast_interactions': 'interaction_data',
            'identifiers': 'identifier_data'
        }

        with self.conn.cursor() as cur:
            if table == 'identity':
                cur.execute(
                    """
                    INSERT INTO identity (display_name, first_name, last_name, identity_data)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (
                        data.get('displayName'),
                        data.get('firstName'),
                        data.get('lastName'),
                        json.dumps(data)
                    )
                )
            elif table == 'wrapped_data':
                # Extract year from filename or data
                year = None
                if 'Wrapped2024' in filename:
                    year = 2024
                cur.execute(
                    """
                    INSERT INTO wrapped_data (year, wrapped_data)
                    VALUES (%s, %s)
                    """,
                    (year, json.dumps(data))
                )
            else:
                # Generic JSONB storage
                column_name = column_map.get(table, 'data')
                cur.execute(
                    f"""
                    INSERT INTO {table} ({column_name})
                    VALUES (%s)
                    """,
                    (json.dumps(data),)
                )

        self.conn.commit()
        print(f"  {filename} loaded successfully")
        return True

    def load_kaggle_spotify_songs(self, csv_path: str) -> int:
        """Load Kaggle Spotify songs dataset with audio features and lyrics"""
        print("\n" + "=" * 60)
        print("Loading Kaggle Spotify songs dataset...")
        print("=" * 60)

        file_path = Path(csv_path)
        if not file_path.exists():
            print(f"  {csv_path} not found, skipping...")
            return 0

        total_records = 0
        batch_size = 10000
        records = []

        with open(file_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)

            for row in reader:
                # Convert numeric fields, handling empty strings
                def safe_float(val):
                    try:
                        return float(val) if val else None
                    except (ValueError, TypeError):
                        return None

                def safe_int(val):
                    try:
                        return int(float(val)) if val else None
                    except (ValueError, TypeError):
                        return None

                records.append((
                    row.get('artist_name'),
                    row.get('song_name'),
                    row.get('language'),
                    row.get('lyrics'),
                    row.get('genres'),
                    safe_float(row.get('new_artist_popularity')),
                    safe_float(row.get('acousticness')),
                    safe_float(row.get('danceability')),
                    safe_float(row.get('energy')),
                    safe_float(row.get('instrumentalness')),
                    safe_int(row.get('key')),
                    safe_float(row.get('liveness')),
                    safe_float(row.get('loudness')),
                    safe_int(row.get('mode')),
                    safe_float(row.get('speechiness')),
                    safe_float(row.get('tempo')),
                    safe_float(row.get('time_signature')),
                    safe_float(row.get('valence')),
                    safe_int(row.get('duration_ms')),
                ))

                # Batch insert
                if len(records) >= batch_size:
                    with self.conn.cursor() as cur:
                        execute_values(
                            cur,
                            """
                            INSERT INTO kaggle.spotify_songs (
                                artist_name, song_name, language, lyrics, genres,
                                artist_popularity, acousticness, danceability, energy,
                                instrumentalness, key, liveness, loudness, mode,
                                speechiness, tempo, time_signature, valence, duration_ms
                            )
                            VALUES %s
                            """,
                            records
                        )
                    self.conn.commit()
                    total_records += len(records)
                    print(f"    Loaded {total_records:,} records...")
                    records = []

        # Insert remaining records
        if records:
            with self.conn.cursor() as cur:
                execute_values(
                    cur,
                    """
                    INSERT INTO kaggle.spotify_songs (
                        artist_name, song_name, language, lyrics, genres,
                        artist_popularity, acousticness, danceability, energy,
                        instrumentalness, key, liveness, loudness, mode,
                        speechiness, tempo, time_signature, valence, duration_ms
                    )
                    VALUES %s
                    """,
                    records
                )
            self.conn.commit()
            total_records += len(records)

        print(f"\n  Total Kaggle Spotify songs loaded: {total_records:,}")
        return total_records

    def load_kaggle_movies(self, csv_path: str) -> int:
        """Load Kaggle movies dataset"""
        print("\n" + "=" * 60)
        print("Loading Kaggle movies dataset...")
        print("=" * 60)

        file_path = Path(csv_path)
        if not file_path.exists():
            print(f"  {csv_path} not found, skipping...")
            return 0

        records = []

        with open(file_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)

            for row in reader:
                # Parse release date
                release_date = None
                if row.get('release_date'):
                    try:
                        release_date = datetime.strptime(row['release_date'], "%Y-%m-%d").date()
                    except (ValueError, TypeError):
                        pass

                # Convert numeric fields
                def safe_float(val):
                    try:
                        return float(val) if val else None
                    except (ValueError, TypeError):
                        return None

                def safe_int(val):
                    try:
                        return int(float(val)) if val else None
                    except (ValueError, TypeError):
                        return None

                records.append((
                    safe_int(row.get('id')),
                    row.get('title'),
                    row.get('overview'),
                    release_date,
                    safe_float(row.get('popularity')),
                    safe_float(row.get('vote_average')),
                    safe_int(row.get('vote_count')),
                ))

        if records:
            with self.conn.cursor() as cur:
                execute_values(
                    cur,
                    """
                    INSERT INTO kaggle.movies (
                        tmdb_id, title, overview, release_date,
                        popularity, vote_average, vote_count
                    )
                    VALUES %s
                    """,
                    records
                )
            self.conn.commit()

        print(f"  Total Kaggle movies loaded: {len(records):,}")
        return len(records)

    def load_kaggle_datasets(self, datasets_dir: str = None) -> Dict[str, int]:
        """Load all Kaggle datasets from the datasets directory"""
        print("\n" + "=" * 70)
        print(" " * 15 + "LOADING KAGGLE DATASETS")
        print("=" * 70)

        # Default to datasets/ in the same directory as this script
        if datasets_dir is None:
            datasets_dir = Path(__file__).parent / "datasets"
        else:
            datasets_dir = Path(datasets_dir)

        counts = {
            'spotify_songs': 0,
            'movies': 0
        }

        # Load Spotify songs dataset
        spotify_csv = datasets_dir / "final_dataset_V4.csv"
        if spotify_csv.exists():
            counts['spotify_songs'] = self.load_kaggle_spotify_songs(str(spotify_csv))

        # Load movies dataset (it's actually a CSV despite .xls extension)
        movies_csv = datasets_dir / "movies.xls"
        if movies_csv.exists():
            counts['movies'] = self.load_kaggle_movies(str(movies_csv))

        print("\n" + "=" * 70)
        print(" " * 15 + "KAGGLE DATASETS LOADING COMPLETE!")
        print("=" * 70)
        print(f"\n  Spotify songs: {counts['spotify_songs']:,}")
        print(f"  Movies: {counts['movies']:,}")

        return counts

    def load_all(self):
        """Load all data from the Spotify account export"""
        print("\n" + "=" * 70)
        print(" " * 15 + "SPOTIFY ACCOUNT DATA LOADER")
        print("=" * 70)

        try:
            # Load streaming history
            self.load_streaming_history()

            # Load extended streaming history
            self.load_extended_streaming_history()

            # Load playlists
            self.load_playlists()

            # Load library
            self.load_library()

            # Load user data
            self.load_user_data()

            # Load search queries
            self.load_search_queries()

            # Load following
            self.load_following()

            # Load podcast interactions (rated shows)
            self.load_podcast_interactions()

            # Load other JSON files
            self.load_json_file("Identity.json", "identity")
            self.load_json_file("Identifiers.json", "identifiers")
            self.load_json_file("Inferences.json", "inferences")
            self.load_json_file("Marquee.json", "marquee_interactions")
            self.load_json_file("Payments.json", "payments")
            self.load_json_file("Wrapped2024.json", "wrapped_data")
            self.load_json_file("UserPrompts.json", "user_prompts")
            self.load_json_file("YourSoundCapsule.json", "sound_capsule")

            print("\n" + "=" * 70)
            print(" " * 20 + "LOADING COMPLETE!")
            print("=" * 70)
            print("\nYour Spotify account data has been successfully loaded into PostgreSQL.")
            print("\nYou can now query your data using SQL. Examples:")
            print("  - Most played artists: SELECT artist_name, COUNT(*) FROM streaming_history GROUP BY artist_name ORDER BY count DESC LIMIT 10;")
            print("  - Listening by hour: SELECT EXTRACT(HOUR FROM end_time) as hour, COUNT(*) FROM streaming_history GROUP BY hour ORDER BY hour;")
            print("  - Total listening time: SELECT SUM(ms_played)/1000/60/60 as hours FROM streaming_history;")

        except Exception as e:
            print(f"\nError during loading: {e}")
            import traceback
            traceback.print_exc()
            raise

    def close(self):
        """Close database connection"""
        if self.conn:
            self.conn.close()


def main():
    """Main entry point"""
    import argparse

    parser = argparse.ArgumentParser(
        description="Load Spotify account data export into PostgreSQL",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Use default location (../Spotify Account Data)
  python load_account_data.py

  # Specify custom path
  python load_account_data.py "/path/to/my spotify data"

  # Use environment variable
  export SPOTIFY_DATA_DIR="/path/to/data"
  python load_account_data.py
        """
    )
    parser.add_argument(
        "data_directory",
        nargs='?',
        default=None,
        help="Path to directory containing Spotify account data JSON files"
    )

    args = parser.parse_args()

    # Determine data directory from: CLI arg > env var > default
    data_dir = (
        args.data_directory or
        os.getenv("SPOTIFY_DATA_DIR") or
        "../Spotify Account Data"
    )

    # Check for required environment variables
    db_name = os.getenv("DB_NAME", "spotify_account_data")
    db_user = os.getenv("DB_USER", "spotify_user")

    print(f"\nDatabase Configuration:")
    print(f"  Host: {os.getenv('DB_HOST', 'localhost')}")
    print(f"  Port: {os.getenv('DB_PORT', '5433')}")
    print(f"  Database: {db_name}")
    print(f"  User: {db_user}")
    print(f"\nData Directory: {data_dir}")

    try:
        loader = SpotifyAccountDataLoader(data_dir)
        loader.load_all()
    except Exception as e:
        print(f"\nFatal error: {e}")
        sys.exit(1)
    finally:
        if 'loader' in locals():
            loader.close()


if __name__ == "__main__":
    main()
