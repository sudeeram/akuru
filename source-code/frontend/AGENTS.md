# AKURU frontend instructions

## Frontend styling

- Treat styling as part of every student-, parent-, operator-, or admin-facing UI change.
- Reuse AKURU’s shared components in `components/ui` and `components/portal` first. Use Tailwind CSS utilities for layout, spacing, and responsive behaviour.
- Match nearby screens and the compact AKURU design. Use the existing shared controls for form fields, dropdowns, buttons, tables, and drawers.
- Put reusable styles in shared components or theme tokens so new screens inherit them.
- Verify keyboard and focus behaviour, and check desktop and mobile layouts when a browser is available. Report any visual checks that remain pending.
