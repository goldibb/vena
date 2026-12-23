import { createProject as save } from "./api";

export const ProjectForm = () => (
  <button onClick={() => save("new")}>Create</button>
);
