# Permissions

Implemented in one place: `app/permissions.py`.

## Global circle model
- Each user has a **circle** ("My people"): other users, each with ONE global level: read or contribute.
- The owner toggles **Shared** on nodes (whole subtree) and on individual recipes (recipe only, node stays private).
- Circle members see shared items at their global level. Changing/removing a person applies to everything at once.
- Only owners can share, manage the circle and delete. No re-sharing.

| Level | View | Add | Modify | Delete |
|---|---|---|---|---|
| read | yes | no | no | no |
| contribute | yes | yes | yes | no |
| owner | yes | yes | yes | yes |

## Recipe rights
Best of: owner; member level if the recipe itself is shared; member level on any shared node containing it.

## Recipe references
A recipe can be placed in other nodes of the owner's tree by reference (no copy). Circle members with
contribute rights can edit the original through it. Only the owner removes a reference; only the owner
deleting the recipe removes it everywhere.

Moving a recipe moves only that placement; the original and other references stay put.

## Comments
Anyone who can view a recipe can comment (read-only included). Authors delete their own; the recipe owner deletes any.

## Accounts
Admin-approved registration (`pending` → `active`), admin can disable users and reset passwords.
