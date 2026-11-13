/** The number shown for a station: two digits, counting from 01 (ids are 0-based). */
export const stationNumber = (id: number): string => String(id + 1).padStart(2, '0');
