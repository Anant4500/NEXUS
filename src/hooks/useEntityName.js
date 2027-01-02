import { useMemo } from 'react';

/** The name of the entity a page is filtered to (`?entity=<id>`), or null. */
export function useEntityName(entities, entityId) {
  return useMemo(
    () => (entityId
      ? entities?.find((e) => String(e.id) === entityId)?.canonical_name || null
      : null),
    [entityId, entities]
  );
}
