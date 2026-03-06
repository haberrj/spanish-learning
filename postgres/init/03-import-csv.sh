#!/bin/bash
psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\COPY words(rank, article, spanish, english, part_of_speech) FROM '/docker-entrypoint-initdb.d/spanish-words.csv' CSV HEADER;"
