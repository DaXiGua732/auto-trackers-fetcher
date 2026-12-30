# auto-trackers-fetcher

[English](README.md) · [简体中文](README.zh-CN.md) · **Español** · [日本語](README.ja.md)

Dos listas de trackers públicos de BitTorrent en texto plano. Cada hora, GitHub Actions intenta actualizar las listas con datos de seis proyectos, elimina duplicados y comprueba las direcciones. **No necesitas Python para suscribirte.**

## Suscribirse desde el cliente

Empieza por la lista **Best**. Si tu cliente admite actualizaciones automáticas desde una URL, copia la dirección de GitHub Raw en la configuración de trackers. Si solo acepta direcciones individuales, abre el enlace y pega el **contenido** del archivo. Las réplicas de jsDelivr pueden tardar en actualizarse.

| Lista | GitHub Raw | jsDelivr |
| --- | --- | --- |
| Best · uso habitual | [tracker.txt](https://raw.githubusercontent.com/DaXiGua732/auto-trackers-fetcher/main/tracker.txt) | [tracker.txt](https://cdn.jsdelivr.net/gh/DaXiGua732/auto-trackers-fetcher@main/tracker.txt) |
| All · mayor cobertura | [all_trackers.txt](https://raw.githubusercontent.com/DaXiGua732/auto-trackers-fetcher/main/all_trackers.txt) | [all_trackers.txt](https://cdn.jsdelivr.net/gh/DaXiGua732/auto-trackers-fetcher@main/all_trackers.txt) |

Los trackers ayudan a encontrar a otros usuarios que comparten el mismo torrent. No alojan archivos ni garantizan mayor velocidad. **No añadas trackers públicos a torrents privados**: el operador puede ver tu dirección IP y el identificador del torrent (info hash).

Clientes de código abierto: [qBittorrent](https://github.com/qbittorrent/qBittorrent), [qBittorrent Enhanced Edition](https://github.com/c0re100/qBittorrent-Enhanced-Edition), [Transmission](https://github.com/transmission/transmission), [LibreTorrent para Android](https://github.com/proninyaroslav/libretorrent) y [Motrix](https://github.com/agalwood/Motrix). Las opciones de suscripción dependen del cliente y de la versión.

## Ejecutar el programa

Usa Python 3.8 o posterior, preferiblemente una versión con soporte vigente. Ejecuta los comandos desde el directorio del repositorio. Si actualizas una instalación anterior, vuelve a instalar las dependencias: ahora se usa `urllib3` en lugar de `requests`.

**Privacidad:** el programa se conecta directamente a las fuentes y a los trackers. No utiliza automáticamente `HTTP_PROXY`, `HTTPS_PROXY` ni `.netrc`. Si necesitas pasar por un proxy, utiliza las listas publicadas.

```bash
python -m pip install -r requirements.txt
python auto-trackers-fetcher.py --lang es --help

# Consultar las fuentes de Best sin conectarse
python auto-trackers-fetcher.py --lang es --group best --list-sources

# Revisar los cambios antes de actualizar ambas listas
python auto-trackers-fetcher.py --lang es --dry-run
python auto-trackers-fetcher.py --lang es

# Actualizar solo All en otro directorio
python auto-trackers-fetcher.py --lang es --group all --max-workers 8 --output-dir ./lists
```

### Idioma y opciones

`--lang` tiene prioridad sobre la detección automática. El programa usa el primer valor disponible entre `LC_ALL`, `LC_MESSAGES`, `LANG` y la configuración regional del sistema. Por ejemplo, `es_MX.UTF-8` selecciona el español. Si el idioma del sistema no está disponible, se usa el inglés. El idioma no cambia las URL ni el contenido de los archivos.

| Opción | Función |
| --- | --- |
| `--lang {en,zh,es,ja}` | Inglés, chino simplificado, español o japonés |
| `--group best` / `--group all` | Procesar solo esa lista; por defecto se procesan ambas |
| `--list-sources` | Mostrar nombres de archivo, fuentes y réplicas sin acceder a la red |
| `--output-dir DIR` | Guardar en `DIR` en lugar del directorio actual; se crea si no existe |
| `--dry-run` | Descargar, comprobar y comparar sin crear directorios ni archivos |
| `--max-workers N` | Limitar los hilos de comprobación a 1–64 (por defecto, 20) |
| `--log-level LEVEL` | `DEBUG`, `INFO` (predeterminado), `WARNING` o `ERROR` |
| `--no-validate` | Omitir DNS y HTTP, manteniendo el filtro de URL. Úsalo solo con `--dry-run` para diagnosticar problemas |
| `-h`, `--help` | Mostrar la ayuda |

## Fuentes y comprobaciones

Las dos listas comparten ocho direcciones principales. Se programa una descarga por fuente, con un máximo de diez descargas simultáneas. Cada nombre de host se resuelve una vez y cada URL se comprueba una vez por ejecución. Las fuentes pueden compartir datos.

| Proyecto | Best | All |
| --- | --- | --- |
| [ngosang/trackerslist](https://github.com/ngosang/trackerslist) | `trackers_best.txt` | `trackers_all.txt` |
| [XIU2/TrackersListCollection](https://github.com/XIU2/TrackersListCollection) | `best.txt` | `all.txt` |
| [newTrackon](https://newtrackon.com/) | `/api/stable` | `/api/stable` |
| [newTrackon NZ](https://newtrackon.co.nz/list) · en línea, puntuación ≥90, al menos 7 días en la lista | `/api/stable` | `/api/stable` |
| [evilbit](https://tracker.evilbit.de/lists) · responde ahora, al menos 10 días de seguimiento y disponibilidad ≥95 % en el período de 30 días | `/api/list` | `/api/list` |
| [Trackers.Run](https://trackers.run/about/) · comprobaciones automáticas de IPv4 e IPv6 | — | [UDP, HTTP, HTTPS](https://trackers.run/s/wp_up_hp_hs_v4_v6.txt) |

- **Descarga:** solo HTTPS, sin redirecciones. Si GitHub Raw falla o devuelve una lista no válida de ngosang, se prueba inmediatamente la réplica correspondiente de jsDelivr. Hay tres intentos en total por fuente, incluida la réplica. Ante errores transitorios, 429 y 5xx, se aumenta la espera entre intentos. Se descartan respuestas comprimidas, vacías, no codificadas en UTF-8 o de más de 256 KiB o 1024 trackers únicos.
- **Direcciones:** se aceptan `udp`, `http` y `https` con la ruta `/announce` o `/announce.php`. No se admiten credenciales, parámetros de consulta, fragmentos, puertos no válidos ni IP no públicas. UDP requiere un puerto. Se normalizan el protocolo y el host, se eliminan las barras finales y se ordenan las URL sin duplicados.
- **DNS:** todas las direcciones resueltas deben ser públicas. **Para UDP solo se comprueba la dirección**, no se establece una conexión con el tracker.
- **HTTP(S):** se usa una IP comprobada, conservando el encabezado Host y verificando el nombre del certificado TLS. No se envían datos del torrent ni se siguen redirecciones. Solo se leen las cabeceras. Las respuestas 2xx, 400 y 403 indican que el servicio responde, no que acepte un anuncio ni que sea fiable.

## Si falla la actualización

Cada lista se compara y reemplaza de forma atómica e independiente. Si no hay cambios, no se escribe nada. Se conserva el archivo anterior si no se puede leer, si no quedan entradas o si la cantidad disminuye **más del 20 % y en más de cinco entradas**. El fallo de una fuente no necesariamente impide la actualización.

Si desaparecen muchos trackers, ejecuta `python auto-trackers-fetcher.py --lang es --dry-run --log-level DEBUG`. Si muchos dominios distintos devuelven `198.18.x.x` o `198.19.x.x`, comprueba el modo Fake-IP del proxy. Usa un servicio DNS que devuelva IP públicas o las listas publicadas. Prueba con un `--output-dir` nuevo antes de sustituir archivos. No desactives las comprobaciones para sobrescribir una lista verificada.

Códigos de salida: `0` éxito, incluida la simulación o la consulta de fuentes; `1` fallo de actualización o protección del archivo; `2` argumentos no válidos; `130` interrupción.

## Desarrollo y actualización automática

- Modifica [el programa](auto-trackers-fetcher.py), no los archivos generados. `STABLE_URLS` contiene las fuentes compartidas; `BEST_TRACKER_URLS` y `ALL_TRACKER_URLS` definen cada grupo.
- Ejecuta [las pruebas sin conexión](test_auto_trackers.py) con `python -m unittest -v test_auto_trackers`. Se usan directorios temporales.
- El [flujo de GitHub Actions](.github/workflows/update-trackers.yml) se programa cada hora en punto (UTC). Para iniciarlo manualmente, selecciona **Actions → Auto Update Trackers → Run workflow**. Solo se guardan cambios si la ejecución termina correctamente y las listas han cambiado.

[Licencia MIT](LICENSE). Proyecto creado con ayuda de Gemini para el aprendizaje y el intercambio de conocimientos técnicos.
