FROM quay.io/keycloak/keycloak:26.6@sha256:0aae0de7fca85525f727d3354df17896092de8bb26ae4c12d89c77e5df8cbce4
USER 0
RUN mkdir -p /opt/keycloak/data/import && chmod 0755 /opt/keycloak/data/import
COPY --chmod=0444 leadmaxx-realm.json /opt/keycloak/data/import/leadmaxx-realm.json
USER 1000
