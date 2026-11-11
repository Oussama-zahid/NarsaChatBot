/** Concatène des classes CSS en ignorant les valeurs falsy : cn('a', cond && 'b'). */
export function cn(...classes) {
  return classes.filter(Boolean).join(' ');
}
