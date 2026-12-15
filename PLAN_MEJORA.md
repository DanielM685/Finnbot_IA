### Context
El proyecto Finnbot_IA actualmente usa archivos JSON para almacenar todos los datos (transacciones, contexto de usuario, productos). Aunque esto funciona bien para una demo, presenta limitaciones de escalabilidad para un entorno bancario real con alto volumen de datos y múltiples usuarios concurrentes. El objetivo es redesignar la capa de acceso a datos para facilitar la migración futura a una base de datos real, mejorar el rendimiento mediante caché y consultas optimizadas, y mantener la compatibilidad hacia atrás para la demo actual.

### Recommended Approach
Implementar una capa de abstracción de datos usando el patrón Repository que permita:
1. Mantener una interfaz consistente sin importar el almacenamiento subyacente
2. Proveer implementaciones JSON (para compatibilidad) y SQLite (para demo mejorada)
3. Implementar caché simple para lecturas frecuentes
4. Optimizar consultas para evitar cargar datasets completos innecesariamente
5. Usar una fábrica o mecanismo de selección para cambiar entre implementaciones (vía variable de entorno o configuración)

### Critical Files to be Modified
Se crearán nuevos archivos y se modificarán algunos existentes:

**Nuevos archivos a crear:**
- `src/data_access/__init__.py` - Paquete de acceso a datos
- `src/data_access/base_repository.py` - Clases base/interfaces para repositorios
- `src/data_access/json_repositories.py` - Implementaciones JSON (mantienen compatibilidad)
- `src/data_access/sqlite_repositories.py` - Implementaciones SQLite para demo
- `src/data_access/repository_factory.py` - Factoría para seleccionar implementación
- `src/data_access/cache.py` - Sistema simple de caché

**Archivos existentes a modificar:**
- `src/agent.py` - Usar repositorios en lugar de acceso directo a JSON
- `src/savings_agent.py` - Usar repositorios
- `src/employee_agent.py` - Usar repositorios
- `src/knowledge.py` - Usar repositorios para productos
- `src/transactions.py` - Refactorizar para usar repositorio de transacciones
- `src/user_context.py` - Refactorizar para usar repositorio de contexto

### Existing Functions and Utilities to Reuse
- Las funciones actuales de carga JSON en transactions.py, user_context.py y knowledge.py pueden migrarse a las implementaciones JSON de los repositorios
- El patrón de rutas configurables en agent.py (_set_rutas) puede extenderse para incluir selección de almacenamiento
- Las funciones de formateo de montos (_fmt) pueden mantenerse o moverse a un lugar común
- El flujo general de los agentes permanece igual, solo cambia la forma de obtener los datos

### Verification
Después de implementar los cambios, verificar por:
1. **Compatibilidad hacia atrás**: La aplicación debe funcionar exactamente igual cuando se usa la implementación JSON (modo por defecto para demo)
2. **Funcionalidad SQLite**: Al cambiar a modo SQLite, la aplicación debe funcionar con los mismos datos almacenados en una base de datos SQLite
3. **Rendimiento**: Medir mejoramiento en tiempos de respuesta para consultas frecuentes
4. **Pruebas unitarias**: Crear pruebas simples para cada repositorio verificando que las operaciones CRUD funcionan correctamente
5. **Integración**: Verificar que los agentes pueden obtener contexto, procesar transacciones y consultar productos correctamente con ambas implementaciones

### Critical Files for Implementation
- src/data_access/base_repository.py (definir interfaces)
- src/data_access/json_repositories.py (implementación JSON)
- src/data_access/sqlite_repositories.py (implementación SQLite)
- src/data_access/repository_factory.py (selección de implementación)
- src/agent.py (actualizar para usar repositorios)
- src/transactions.py (refactorizar)
- src/user_context.py (refactorizar)
- src/knowledge.py (actualizar)