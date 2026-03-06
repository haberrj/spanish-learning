CREATE TABLE words (
    id SERIAL PRIMARY KEY,
    rank INT,
    article TEXT,
    spanish TEXT,
    english TEXT,
    part_of_speech TEXT
);

CREATE TABLE attempts (
    id SERIAL PRIMARY KEY,
    word_id INT REFERENCES words(id),
    correct BOOLEAN,
    timestamp TIMESTAMP
);

CREATE TABLE wrong_words (
    word_id INT PRIMARY KEY REFERENCES words(id),
    wrong_count INT DEFAULT 0
);
