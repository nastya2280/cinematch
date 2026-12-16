// Настройки стенда. Файл виден в браузере: токены и пароли сюда не пишем.
window.CINEMATCH_CONFIG = {
  // Пусто: API на том же адресе, запросы /api передаёт nginx.
  // Если API живёт отдельно, укажите адрес без «/» в конце, добавьте адрес сайта
  // в CORS_ORIGINS Backend и адрес API в connect-src в frontend/nginx.conf.
  API_URL: "",
  REQUEST_TIMEOUT_MS: 10000,
  // true: ответы берутся из mock/catalog.json, Backend не нужен. Для приёмки и замеров только false.
  USE_MOCK: false,
};
