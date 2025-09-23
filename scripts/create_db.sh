set -e

export $(grep -v '^#' ../.env | xargs)

PGPASSWORD="$DB_PASSWORD" psql \
    -U "$DB_USER" \
    -h "$DB_HOST" \
    -p "$DB_PORT" \
    -c "CREATE DATABASE $DB_NAME;"

echo "Database $DB_NAME created successfully."



