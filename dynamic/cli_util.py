def parse_user_ids(user_ids_file):
    user_ids = []
    with open(user_ids_file, encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            user_id, separator, comment = line.partition("#")
            user_id = user_id.strip()
            if not user_id:
                continue
            if not user_id.isascii() or not user_id.isdecimal():
                raise ValueError(f"Invalid user ID in {user_ids_file}:{line_number}: "
                                 "expected digits before an optional # comment")
            user_ids.append((int(user_id), comment.strip() if separator else ""))

    if not user_ids:
        raise ValueError(f"No user IDs found in {user_ids_file}")
    return user_ids
