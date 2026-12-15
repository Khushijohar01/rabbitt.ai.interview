FROM postgres:17.12-bookworm@sha256:1eff563f6c868b9b433566e9f3cf6e5c79fbd3b95bf70ec7277d376cdbfc50d7
COPY --chmod=0444 01-health-role.sh /docker-entrypoint-initdb.d/01-health-role.sh
COPY --chmod=0444 bootstrap.sql /opt/leadmaxx-bootstrap.sql
