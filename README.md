# EEVDF Scheduler Data Collection

Este proyecto recolecta datos del scheduler EEVDF (Earliest Eligible Virtual Deadline First) de Linux 6.12 usando BPF probes.

## Requisitos

- Linux kernel 6.12 con EEVDF scheduler
- BCC (BPF Compiler Collection)
- Python 3 con módulo `bcc`
- Permisos de root (para adjuntar probes BPF)

## Instalación de dependencias

```bash
# Ubuntu/Debian
sudo apt-get install bpfcc-tools python3-bpfcc

# O con pip
pip install bcc
```

## Ejecución

### Opción 1: Ejecutar hasta CTRL-C

Recolecta datos indefinidamente hasta que presiones CTRL-C:

```bash
cd /home/gic/Documents/Alvaro/migration-data-collection-jd
sudo python3 next_task.py -o datos_eevdf
```

### Opción 2: Ejecutar durante un comando

Recolecta datos mientras se ejecuta un comando específico:

```bash
cd /home/gic/Documents/Alvaro/migration-data-collection-jd
sudo python3 next_task.py -o datos_eevdf -- sleep 10
```

### Opción 3: Con salida en consola

Para ver los datos en tiempo real:

```bash
cd /home/gic/Documents/Alvaro/migration-data-collection-jd
sudo python3 next_task.py -o datos_eevdf --console -- ./tu_programa
```

## Opciones

| Opción | Descripción |
|--------|-------------|
| `-o PREFIX` | Prefijo para archivos de salida (default: `out`) |
| `--console` | Mostrar datos en tiempo real en consola |
| `--energy-glob GLOB` | Patrón para archivos energy_uj |
| `--wrap-bits {32,64}` | Ancho del contador de energía |
| `--save-stdout FILE` | Archivo para stdout del comando |
| `--save-stderr FILE` | Archivo para stderr del comando |
| `--merge-stderr` | Combinar stderr con stdout |

## Archivos de salida

- `PREFIX.csv` - Datos de scheduling en formato CSV
- `PREFIX.cmd.stdout` - Salida estándar del comando ejecutado
- `PREFIX.cmd.stderr` - Salida de error del comando ejecutado

## Campos EEVDF recolectados

El CSV incluye los siguientes campos específicos de EEVDF:

| Campo | Descripción |
|-------|-------------|
| `task_vruntime` | Virtual runtime de la tarea |
| `task_deadline` | Deadline virtual de la tarea (EEVDF) |
| `task_slice` | Time slice asignado a la tarea |
| `task_vlag` | Virtual lag para elegibilidad |
| `task_min_vruntime` | Mínimo vruntime tracking |
| `next_deadline` | Deadline de la tarea elegida |
| `next_slice` | Slice de la tarea elegida |

## Diferencias con CFS

En EEVDF, las tareas se ordenan por `deadline` en lugar de solo `vruntime`:
- Una tarea es **elegible** cuando `vruntime <= min_vruntime`
- Entre las elegibles, se elige la de **menor deadline**
- El `deadline = vruntime + slice/weight`
