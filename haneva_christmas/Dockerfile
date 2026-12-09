FROM ghcr.io/home-assistant/base:latest AS runtime
RUN apk add --no-cache python3 py3-pillow libseccomp
WORKDIR /app
COPY christmas.py christmas.html server.py sandbox.py ./

FROM ghcr.io/home-assistant/base:latest
COPY --from=runtime / /sandbox/
COPY run.sh /run-christmas.sh
RUN mkdir -p /sandbox/persist && chmod 755 /run-christmas.sh
CMD ["/run-christmas.sh"]
