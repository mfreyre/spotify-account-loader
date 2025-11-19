# Spotify Database Joins Guide

## Overview

The Spotify database uses URI-based relationships to connect extended streaming history with playlists. Since the relationship is many-to-many (tracks can be played many times and appear in multiple playlists), we use **materialized views** for efficient querying.

## Key Join Columns

| Table | Join Column | Description |
|-------|-------------|-------------|
| `extended_streaming_history` | `spotify_track_uri` | Spotify URI for tracks |
| `playlist_items` | `track_uri` | Spotify URI for tracks in playlists |
| `playlists` | `id` | Playlist ID (FK from `playlist_items.playlist_id`) |
| `library_tracks` | `uri` | Spotify URI for library tracks |

## Materialized Views (Pre-Built Joins)

### 1. `track_playlist_listening`
Pre-joins extended streaming history with playlist data by URI.

**Columns:**
- `spotify_track_uri` - Track URI
- `track_name`, `artist_name`, `album_name` - Track metadata
- `total_plays` - Total number of plays
- `days_played` - Number of unique days played
- `first_play`, `last_play` - First and last play timestamps
- `total_ms_played` - Total milliseconds played
- `in_num_playlists` - Number of playlists containing this track
- `playlist_names` - Array of playlist names

**Example Query:**
```sql
-- Top 10 most-played tracks with playlist info
SELECT
    track_name,
    artist_name,
    total_plays,
    in_num_playlists,
    ROUND(total_ms_played::numeric / 1000 / 60, 2) as total_minutes
FROM track_playlist_listening
ORDER BY total_plays DESC
LIMIT 10;
```

### 2. `playlist_listening_stats`
Aggregates listening statistics for each playlist.

**Columns:**
- `playlist_id`, `playlist_name` - Playlist identifiers
- `total_tracks` - Number of tracks in playlist
- `unique_track_uris` - Unique track URIs
- `total_plays_from_playlist` - Total plays from this playlist
- `total_hours` - Total hours listened
- `days_listened` - Number of days listened
- `first_play_from_playlist`, `last_play_from_playlist` - Date range

**Example Query:**
```sql
-- Top playlists by listening time
SELECT
    playlist_name,
    total_tracks,
    total_plays_from_playlist,
    total_hours,
    days_listened
FROM playlist_listening_stats
WHERE total_plays_from_playlist > 0
ORDER BY total_hours DESC
LIMIT 20;
```

## Manual Join Examples

### Join 1: Streaming History + Playlists (URI-based)
```sql
SELECT
    p.name as playlist,
    esh.master_metadata_track_name as track,
    COUNT(*) as times_played,
    SUM(esh.ms_played) / 1000 / 60 as minutes
FROM extended_streaming_history esh
INNER JOIN playlist_items pi
    ON esh.spotify_track_uri = pi.track_uri
INNER JOIN playlists p
    ON pi.playlist_id = p.id
GROUP BY p.name, track
ORDER BY times_played DESC;
```

### Join 2: Tracks in Both Library and Playlists
```sql
SELECT
    lt.track,
    lt.artist,
    COUNT(DISTINCT pi.playlist_id) as in_playlists,
    COUNT(esh.id) as times_played
FROM library_tracks lt
LEFT JOIN playlist_items pi
    ON lt.uri = pi.track_uri
LEFT JOIN extended_streaming_history esh
    ON lt.uri = esh.spotify_track_uri
GROUP BY lt.track, lt.artist
ORDER BY times_played DESC;
```

### Join 3: Playlist Overlap Analysis
```sql
-- Find tracks that appear in multiple playlists
SELECT
    pi.track_name,
    pi.artist_name,
    COUNT(DISTINCT pi.playlist_id) as playlist_count,
    ARRAY_AGG(DISTINCT p.name ORDER BY p.name) as playlists
FROM playlist_items pi
INNER JOIN playlists p ON pi.playlist_id = p.id
WHERE pi.track_uri IS NOT NULL
GROUP BY pi.track_name, pi.artist_name, pi.track_uri
HAVING COUNT(DISTINCT pi.playlist_id) > 3
ORDER BY playlist_count DESC
LIMIT 20;
```

### Join 4: Year-over-Year Playlist Listening
```sql
SELECT
    EXTRACT(YEAR FROM esh.ts) as year,
    p.name as playlist,
    COUNT(*) as plays,
    ROUND(SUM(esh.ms_played)::numeric / 1000 / 60 / 60, 2) as hours
FROM extended_streaming_history esh
INNER JOIN playlist_items pi ON esh.spotify_track_uri = pi.track_uri
INNER JOIN playlists p ON pi.playlist_id = p.id
GROUP BY year, p.name
ORDER BY year DESC, hours DESC;
```

### Join 5: Find Unlistened Playlist Tracks
```sql
-- Tracks in playlists you've never played
SELECT
    p.name as playlist,
    pi.track_name,
    pi.artist_name,
    pi.added_date
FROM playlists p
INNER JOIN playlist_items pi ON p.id = pi.playlist_id
LEFT JOIN extended_streaming_history esh
    ON pi.track_uri = esh.spotify_track_uri
WHERE esh.id IS NULL
    AND pi.track_uri IS NOT NULL
ORDER BY p.name, pi.added_date DESC;
```

## Refreshing Materialized Views

After loading new data, refresh the materialized views:

```sql
REFRESH MATERIALIZED VIEW track_playlist_listening;
REFRESH MATERIALIZED VIEW playlist_listening_stats;
```

Or refresh concurrently (doesn't lock the view):
```sql
REFRESH MATERIALIZED VIEW CONCURRENTLY track_playlist_listening;
REFRESH MATERIALIZED VIEW CONCURRENTLY playlist_listening_stats;
```

## Performance Tips

1. **Use materialized views** for frequently-run queries - they're pre-computed
2. **URI joins are indexed** - both `spotify_track_uri` and `track_uri` have indexes
3. **Filter by URI IS NOT NULL** when joining to avoid null key joins
4. **Use EXPLAIN ANALYZE** to check query performance:
   ```sql
   EXPLAIN ANALYZE
   SELECT * FROM track_playlist_listening LIMIT 10;
   ```

## Why Not Foreign Keys?

We can't create formal foreign key constraints because:
1. `spotify_track_uri` can be NULL in extended_streaming_history
2. URIs aren't unique in either table (same track appears multiple times)
3. This is a many-to-many relationship requiring a junction approach

Materialized views solve this by pre-computing the joins efficiently.
