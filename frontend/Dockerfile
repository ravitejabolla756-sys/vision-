FROM node:22-alpine

ENV NODE_ENV=production

RUN addgroup -S app && adduser -S app -G app
USER app
WORKDIR /app

COPY --chown=app:app package.json package-lock.json ./
RUN npm ci

COPY --chown=app:app . .
RUN npm run build

EXPOSE 3000

CMD ["npm", "run", "start"]

