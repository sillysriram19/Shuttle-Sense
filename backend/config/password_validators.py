from django.core.exceptions import ValidationError


class NumberAndSymbolValidator:
    def validate(self, password, user=None):
        if not any(character.isdecimal() for character in password) or not any(
            character.isprintable() and not character.isalnum() and not character.isspace()
            for character in password
        ):
            raise ValidationError(self.get_help_text(), code='password_missing_number_or_symbol')

    def get_help_text(self):
        return 'Your password must contain at least one number and one special symbol.'
