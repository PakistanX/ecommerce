from __future__ import absolute_import

import logging

from dateutil.parser import parse
from django.utils import timezone
from oscar.apps.partner import availability, strategy
from oscar.core.loading import get_model

from ecommerce.core.constants import SEAT_PRODUCT_CLASS_NAME
from ecommerce.courses.utils import get_course_info_from_catalog

logger = logging.getLogger(__name__)


class CourseSeatAvailabilityPolicyMixin(strategy.StockRequired):
    """
    Availability policy for Course seats.

    Child seats are only available if the current date is not beyond the seat's enrollment close date.
    Parent seats are never available.
    """

    @property
    def seat_class(self):
        ProductClass = get_model('catalogue', 'ProductClass')
        return ProductClass.objects.get(name=SEAT_PRODUCT_CLASS_NAME)

    def _enrollment_ends_before_upgrade(self, product):
        """ True if the course run's enrollment_end is set and earlier than the seat's upgrade date (expires). """
        site = getattr(self.request, 'site', None)
        if not (site and product.expires and product.is_seat_product):
            return False
        try:
            enrollment_end = get_course_info_from_catalog(site, product).get('enrollment_end')
        except Exception:  # pylint: disable=broad-except
            # shortcut: fail open if Discovery is down, upgrade to fail closed if that is preferred.
            logger.exception('Unable to fetch enrollment_end for product [%s].', product.id)
            return False
        return bool(enrollment_end) and parse(enrollment_end) < product.expires

    def availability_policy(self, product, stockrecord):
        """ A product is unavailable for non-admin users if the current date is
        beyond the product's expiration date. Products are always available for admin users.
        """

        is_staff = getattr(self.user, 'is_staff', False)
        is_available = product.expires is None or (product.expires >= timezone.now())
        if is_available and not is_staff and self._enrollment_ends_before_upgrade(product):
            return availability.Unavailable()
        if is_staff or is_available:
            return super(CourseSeatAvailabilityPolicyMixin, self).availability_policy(product, stockrecord)

        return availability.Unavailable()


class DefaultStrategy(strategy.UseFirstStockRecord, CourseSeatAvailabilityPolicyMixin,
                      strategy.NoTax, strategy.Structured):
    """ Default Strategy """


class Selector:
    def strategy(self, request=None, user=None, **kwargs):  # pylint: disable=unused-argument
        return DefaultStrategy(request if hasattr(request, 'user') else None)
