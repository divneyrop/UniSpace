export const resourceCsvHeaders = [
  'Name',
  'Type',
  'Campus',
  'Building',
  'Capacity',
  'Status',
  'Features',
]

/**
 * Quote every cell and double embedded quotes. A leading =, +, - or @ is
 * prefixed with an apostrophe so a spreadsheet does not run the text as a
 * formula.
 */
export function csvCell(value) {
  let text = value === null || value === undefined ? '' : String(value)
  if (/^[=+\-@]/.test(text)) text = `'${text}`
  return `"${text.replaceAll('"', '""')}"`
}

export function buildResourceCsv(resources) {
  const lines = resources.map((resource) => [
    resource.name,
    resource.resource_type?.name ?? '',
    resource.building?.campus?.name ?? '',
    resource.building?.name ?? '',
    resource.capacity ?? '',
    resource.status,
    (resource.features ?? []).map((feature) => feature.name).join('; '),
  ].map(csvCell).join(','))

  return [resourceCsvHeaders.map(csvCell).join(','), ...lines].join('\r\n')
}
