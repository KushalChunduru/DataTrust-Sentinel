FROM postgres:17-alpine

LABEL maintainer="DataTrust Sentinel Team"
LABEL description="PostgreSQL 17 with DataTrust Sentinel schema"

ENV POSTGRES_DB=datatrust
ENV POSTGRES_USER=datatrust
ENV POSTGRES_PASSWORD=datatrust

COPY schema/ /docker-entrypoint-initdb.d/schema/
COPY seed/ /docker-entrypoint-initdb.d/seed/
COPY init/ /docker-entrypoint-initdb.d/

EXPOSE 5432

HEALTHCHECK --interval=10s --timeout=5s --retries=5 \
    CMD pg_isready -U $POSTGRES_USER -d $POSTGRES_DB
