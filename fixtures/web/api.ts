export function createProject(name: string): string {
  return `Project: ${name}`;
}

export const createDemo = () => createProject("demo");
