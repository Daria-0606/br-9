
from abc import ABC, abstractmethod

from app.support.types import (
    CheckResult,
    Money,
    checked,
    choice,
    result_code,
)
from app.support.errors import DomainError


class PostingRule(ABC):
    @abstractmethod
    def check(self, entry):
        raise NotImplementedError


class AllowedEntryTypeRule(PostingRule):
    def __init__(self, types):
        self._types = frozenset(types)
        for value in self._types:
            choice(value, ("DEBIT", "CREDIT"), "INVALID_CONFIG")

    def check(self, entry):
        if entry.entry_type not in self._types:
            return CheckResult(False, "ENTRY_TYPE_DENIED")
        return CheckResult(True)


class MaximumEntryAmountRule(PostingRule):
    def __init__(self, maximum):
        if not isinstance(maximum, Money):
            raise DomainError("INVALID_CONFIG")
        self._maximum = maximum

    def check(self, entry):
        entry.amount.same_currency(self._maximum)

        if entry.amount.amount > self._maximum.amount:
            return CheckResult(False, "ENTRY_AMOUNT_LIMIT")

        return CheckResult(True)


class AccountPrefixRule(PostingRule):
    def __init__(self, prefixes):
        try:
            values = tuple(prefixes)
        except TypeError as exc:
            raise DomainError("INVALID_CONFIG") from exc

        if any(
            not isinstance(prefix, str) or not prefix
            for prefix in values
        ):
            raise DomainError("INVALID_CONFIG")

        self._prefixes = frozenset(values)

    def check(self, entry):
        if not any(
            entry.account_id.startswith(prefix)
            for prefix in self._prefixes
        ):
            return CheckResult(False, "ACCOUNT_PREFIX_DENIED")

        return CheckResult(True)


class PostingRuleGroup(PostingRule):
    """Последовательность правил: первый отказ останавливает проверку."""

    def __init__(self, rules):
        try:
            self._rules = tuple(rules)
        except TypeError as exc:
            raise DomainError("INVALID_CONFIG") from exc

        if any(
            not isinstance(rule, PostingRule)
            for rule in self._rules
        ):
            raise DomainError("INVALID_CONFIG")

    def check(self, entry):
        for rule in self._rules:
            result = rule.check(entry)

            # Проверяем корректность результата правила.
            checked(result)

            # Если правило отказало, возвращаем его код ошибки.
            if not result.allowed:
                return CheckResult(
                    False,
                    result_code(result.code)
                )

        return CheckResult(True)


class AmountBandRule(PostingRule):
    def __init__(self, minimum, maximum):
        if (
            not isinstance(minimum, Money)
            or not isinstance(maximum, Money)
        ):
            raise DomainError("INVALID_CONFIG")

        try:
            minimum.same_currency(maximum)
        except DomainError as exc:
            raise DomainError("INVALID_CONFIG") from exc

        if minimum.amount > maximum.amount:
            raise DomainError("INVALID_CONFIG")

        self._minimum = minimum
        self._maximum = maximum

    def check(self, entry):
        entry.amount.same_currency(self._minimum)

        if (
            entry.amount.amount < self._minimum.amount
            or entry.amount.amount > self._maximum.amount
        ):
            return CheckResult(
                False,
                "ENTRY_AMOUNT_OUTSIDE_BAND"
            )

        return CheckResult(True)
