ARG BUILD_FROM
FROM ${BUILD_FROM}

RUN apk add --no-cache python3 py3-numpy py3-scipy py3-yaml ffmpeg

COPY app /app
# Förkompilera, så att Python inte behöver skriva i /app (AppArmor tillåter det inte).
RUN python3 -m compileall -q /app
WORKDIR /app

# with-contenv: s6-overlay i basimagen rensar annars miljön, och då når
# SUPERVISOR_TOKEN (för notiser till Home Assistant) inte fram.
CMD ["/command/with-contenv", "python3", "-u", "/app/tjanst.py"]
