const WORDING_FIELDS = new Set(['review_message', 'human_readable_summary']);

function isRecord(value) {
  return value != null && typeof value === 'object' && !Array.isArray(value);
}

function normalize(value) {
  if (typeof value === 'string') return value.trim().replace(/\s+/g, ' ') || undefined;
  if (Array.isArray(value)) {
    const items = value.map(normalize).filter((item) => item !== undefined);
    return items.length ? items : undefined;
  }
  if (isRecord(value)) {
    const fields = Object.keys(value).sort()
      .map((key) => [key, normalize(value[key])])
      .filter(([, item]) => item !== undefined);
    return fields.length ? Object.fromEntries(fields) : undefined;
  }
  return value ?? undefined;
}

function unmatchedItems(items, otherItems) {
  const remaining = otherItems.map((item) => JSON.stringify(item));
  return items.filter((item) => {
    const index = remaining.indexOf(JSON.stringify(item));
    if (index === -1) return true;
    remaining.splice(index, 1);
    return false;
  });
}

function compare(before, after, path) {
  if (JSON.stringify(before) === JSON.stringify(after)) return [];

  if (isRecord(before) && isRecord(after)) {
    const keys = new Set([...Object.keys(before), ...Object.keys(after)]);
    return [...keys].flatMap((key) => compare(before[key], after[key], [...path, key]));
  }

  if (Array.isArray(before) && Array.isArray(after)) {
    const removed = unmatchedItems(before, after);
    const added = unmatchedItems(after, before);
    if (removed.length || added.length) return [{ path, before: removed, after: added }];
  }

  return [{ path, before, after }];
}

export function getReviewChanges(previous, current) {
  const changes = compare(normalize(previous) || {}, normalize(current) || {}, []);
  const details = changes.filter(({ path }) => !WORDING_FIELDS.has(path[0]));
  return details.length ? details : changes;
}
