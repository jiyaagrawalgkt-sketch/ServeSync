"""Comprehensive end-to-end test suite for Smart Canteen Management System."""
import shutil
import tempfile
from datetime import time
from decimal import Decimal

from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from analytics.services import (
    get_food_waste_intelligence,
    get_overview_metrics,
    get_popular_items,
    get_student_spending_insights,
)
from inventory.models import Inventory
from menu.models import Category, MenuItem
from orders.models import Order, OrderItem, PickupSlot
from orders.services import get_queue_prediction, transition_order_status

TEST_MEDIA_ROOT = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=TEST_MEDIA_ROOT)
class SmartCanteenEndToEndTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TEST_MEDIA_ROOT, ignore_errors=True)
        super().tearDownClass()
    def setUp(self):
        self.student = User.objects.create_user(
            email='student1@lnct.ac.in',
            name='Student One',
            password='Password@123',
            role=User.Role.STUDENT,
            enrollment_number='0103CS231099',
        )
        self.other_student = User.objects.create_user(
            email='student2@lnct.ac.in',
            name='Student Two',
            password='Password@123',
            role=User.Role.STUDENT,
        )
        self.staff = User.objects.create_user(
            email='staff1@lnct.ac.in',
            name='Kitchen Staff',
            password='Password@123',
            role=User.Role.STAFF,
        )
        self.admin = User.objects.create_user(
            email='admin1@lnct.ac.in',
            name='Canteen Admin',
            password='Password@123',
            role=User.Role.ADMIN,
            is_staff=True,
        )

        self.cat = Category.objects.create(name='Snacks', description='Quick bites')
        self.samosa = MenuItem.objects.create(
            name='Samosa',
            description='Crispy samosa',
            price=Decimal('25.00'),
            category=self.cat,
            available=True,
        )
        inv = self.samosa.inventory
        inv.quantity = 10
        inv.availability_status = True
        inv.save()

        self.unavailable_item = MenuItem.objects.create(
            name='Sold Out Burger',
            description='Unavailable burger',
            price=Decimal('60.00'),
            category=self.cat,
            available=False,
        )
        inv2 = self.unavailable_item.inventory
        inv2.quantity = 0
        inv2.availability_status = False
        inv2.save()

        self.slot = PickupSlot.objects.create(
            start_time=time(10, 30),
            end_time=time(11, 0),
            capacity=1,
            booked_count=0,
            is_active=True,
        )

    def test_1_student_registration_and_login_redirect(self):
        client = Client()
        res = client.post(
            reverse('accounts:register'),
            {
                'name': 'New LNCT Student',
                'email': 'newstudent@lnct.ac.in',
                'enrollment_number': '0103CS231111',
                'department': 'CSE',
                'phone': '9876543210',
                'password': 'StrongPassword@123',
                'confirm_password': 'StrongPassword@123',
            },
        )
        self.assertRedirects(res, '/student/dashboard/')
        user = User.objects.get(email='newstudent@lnct.ac.in')
        self.assertEqual(user.role, User.Role.STUDENT)

    def test_2_role_based_redirection_and_unauthorized_prevention(self):
        # Student cannot access kitchen or admin panels
        c = Client()
        c.force_login(self.student)
        self.assertEqual(c.get('/kitchen/dashboard/').status_code, 403)
        self.assertEqual(c.get('/canteen-admin/dashboard/').status_code, 403)
        self.assertEqual(c.get('/student/dashboard/').status_code, 200)

        # Staff can access kitchen, not admin
        c.force_login(self.staff)
        self.assertEqual(c.get('/kitchen/dashboard/').status_code, 200)
        self.assertEqual(c.get('/canteen-admin/dashboard/').status_code, 403)

        # Admin can access admin and kitchen
        c.force_login(self.admin)
        self.assertEqual(c.get('/canteen-admin/dashboard/').status_code, 200)
        self.assertEqual(c.get('/kitchen/dashboard/').status_code, 200)

    def test_3_menu_search_and_category_filtering(self):
        c = Client()
        c.force_login(self.student)
        res = c.get(reverse('menu:student_menu'), {'q': 'Samosa', 'availability': 'available'})
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Samosa')
        self.assertNotContains(res, 'Sold Out Burger')

    def test_4_cart_checkout_token_and_slot_capacity(self):
        c = Client()
        c.force_login(self.student)

        # Cannot add unavailable item
        bad_add = c.post(
            '/api/orders/cart/',
            {'menu_item_id': self.unavailable_item.id, 'quantity': 1},
            content_type='application/json',
        )
        self.assertEqual(bad_add.status_code, 400)

        # Add available item & verify server-computed total
        add_res = c.post(
            '/api/orders/cart/',
            {'menu_item_id': self.samosa.id, 'quantity': 2},
            content_type='application/json',
        )
        self.assertEqual(add_res.status_code, 200)
        self.assertEqual(add_res.json()['total_amount'], '50.00')

        # Update quantity
        patch_res = c.patch(
            '/api/orders/cart/',
            {'menu_item_id': self.samosa.id, 'quantity': 3},
            content_type='application/json',
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()['total_amount'], '75.00')

        # Checkout with idempotency key
        checkout_page = c.get(reverse('orders:student_checkout'))
        self.assertEqual(checkout_page.status_code, 200)
        idem_key = checkout_page.context['idempotency_key']

        order_res = c.post(
            reverse('orders:student_checkout'),
            {'pickup_slot_id': self.slot.id, 'notes': 'Hot please', 'idempotency_key': idem_key},
        )
        self.assertEqual(order_res.status_code, 302)
        order = Order.objects.get(user=self.student)
        self.assertTrue(order.unique_token.startswith('LNCT-'))
        self.assertEqual(order.total_amount, Decimal('75.00'))

        # Inventory deducted & slot booked_count incremented
        self.samosa.inventory.refresh_from_db()
        self.slot.refresh_from_db()
        self.assertEqual(self.samosa.inventory.quantity, 7)
        self.assertEqual(self.slot.booked_count, 1)

        # Duplicate idempotency key via API returns existing order, does not double-create
        dup_res = c.post(
            '/api/orders/',
            {
                'pickup_slot_id': self.slot.id,
                'idempotency_key': idem_key,
                'items': [{'menu_item_id': self.samosa.id, 'quantity': 1}],
            },
            content_type='application/json',
        )
        self.assertEqual(dup_res.status_code, 200)
        self.assertEqual(Order.objects.count(), 1)

        # Another student cannot book full slot (capacity = 1)
        c2 = Client()
        c2.force_login(self.other_student)
        full_res = c2.post(
            '/api/orders/',
            {
                'pickup_slot_id': self.slot.id,
                'items': [{'menu_item_id': self.samosa.id, 'quantity': 1}],
            },
            content_type='application/json',
        )
        self.assertEqual(full_res.status_code, 400)

    def test_5_price_preservation_and_student_order_isolation(self):
        c = Client()
        c.force_login(self.student)
        res = c.post(
            '/api/orders/',
            {
                'pickup_slot_id': self.slot.id,
                'items': [{'menu_item_id': self.samosa.id, 'quantity': 2}],
            },
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 201)
        order_id = res.json()['id']

        # Change menu item price later
        self.samosa.price = Decimal('40.00')
        self.samosa.save()

        oi = OrderItem.objects.get(order_id=order_id)
        self.assertEqual(oi.price_at_purchase, Decimal('25.00'))

        # Other student cannot view or track this order
        c2 = Client()
        c2.force_login(self.other_student)
        self.assertEqual(c2.get(f'/api/orders/{order_id}/').status_code, 403)
        self.assertEqual(c2.get(reverse('orders:student_order_track', args=[order_id])).status_code, 404)

    def test_6_kitchen_workflow_and_invalid_status_transitions(self):
        c_student = Client()
        c_student.force_login(self.student)
        order_res = c_student.post(
            '/api/orders/',
            {
                'pickup_slot_id': self.slot.id,
                'items': [{'menu_item_id': self.samosa.id, 'quantity': 1}],
            },
            content_type='application/json',
        )
        order_id = order_res.json()['id']

        # Student cannot mark order Accepted
        bad_role = c_student.post(
            f'/api/orders/{order_id}/status/',
            {'status': 'Accepted'},
            content_type='application/json',
        )
        self.assertEqual(bad_role.status_code, 403)

        # Kitchen staff sees order in queue
        c_staff = Client()
        c_staff.force_login(self.staff)
        queue = c_staff.get('/api/orders/kitchen-queue/')
        self.assertEqual(queue.status_code, 200)
        self.assertEqual(len(queue.json()['orders']), 1)

        # Invalid jump Placed -> Ready rejected
        bad_jump = c_staff.post(
            f'/api/orders/{order_id}/status/',
            {'status': 'Ready'},
            content_type='application/json',
        )
        self.assertEqual(bad_jump.status_code, 400)

        # Valid progression: Placed -> Accepted -> Preparing -> Ready -> Completed
        for next_st in ['Accepted', 'Preparing', 'Ready', 'Completed']:
            ok_res = c_staff.post(
                f'/api/orders/{order_id}/status/',
                {'status': next_st},
                content_type='application/json',
            )
            self.assertEqual(ok_res.status_code, 200)
            self.assertEqual(ok_res.json()['status'], next_st)

        # Order remains in history and analytics
        metrics = get_overview_metrics()
        self.assertEqual(metrics['completed_orders'], 1)
        self.assertEqual(metrics['total_revenue'], Decimal('25.00'))
        self.assertEqual(get_popular_items()[0]['menu_item__name'], 'Samosa')

    def test_7_inventory_sync_and_seed_command(self):
        # Setting inventory quantity to 0 disables MenuItem.available
        inv = self.samosa.inventory
        inv.quantity = 0
        inv.save()
        self.samosa.refresh_from_db()
        self.assertFalse(self.samosa.available)

        # Seed demo data command executes cleanly
        call_command('seed_demo_data')
        self.assertGreaterEqual(MenuItem.objects.count(), 15)
        self.assertGreaterEqual(Order.objects.count(), 10)

        # Admin analytics and CSV exports work
        c_admin = Client()
        c_admin.force_login(self.admin)
        self.assertEqual(c_admin.get('/canteen-admin/analytics/').status_code, 200)
        csv_res = c_admin.get('/canteen-admin/analytics/export/orders-csv/')
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn('text/csv', csv_res['Content-Type'])

    def test_8_all_pages_render_and_admin_crud(self):
        call_command('seed_demo_data')
        seeded_student = User.objects.get(email='aarav.student@lnct.ac.in')
        seeded_staff = User.objects.get(email='kitchen@lnct.ac.in')
        seeded_admin = User.objects.get(email='admin@lnct.ac.in')
        student_order = Order.objects.filter(user=seeded_student).first()
        any_order = Order.objects.first()

        # Public pages
        pub = Client()
        for url in ['/', '/login/', '/register/']:
            self.assertEqual(pub.get(url).status_code, 200, f'Failed public URL: {url}')

        # Student pages
        sc = Client()
        sc.force_login(seeded_student)
        for url in [
            '/student/dashboard/',
            '/student/menu/',
            f'/student/menu/{self.samosa.id}/',
            '/student/cart/',
            '/student/orders/',
            f'/student/orders/{student_order.id}/confirmation/',
            f'/student/orders/{student_order.id}/track/',
            '/student/profile/',
        ]:
            self.assertEqual(sc.get(url).status_code, 200, f'Failed student URL: {url}')

        # Kitchen pages
        kc = Client()
        kc.force_login(seeded_staff)
        for url in [
            '/kitchen/dashboard/',
            '/kitchen/orders/',
            f'/kitchen/orders/{any_order.id}/',
            '/kitchen/history/',
            '/kitchen/inventory/',
        ]:
            self.assertEqual(kc.get(url).status_code, 200, f'Failed kitchen URL: {url}')

        # Admin pages
        ac = Client()
        ac.force_login(seeded_admin)
        for url in [
            '/canteen-admin/dashboard/',
            '/canteen-admin/users/',
            '/canteen-admin/staff/',
            '/canteen-admin/menu/',
            f'/canteen-admin/menu/{self.samosa.id}/edit/',
            '/canteen-admin/categories/',
            '/canteen-admin/inventory/',
            '/canteen-admin/orders/',
            f'/canteen-admin/orders/{any_order.id}/',
            '/canteen-admin/analytics/',
            '/canteen-admin/analytics/export/sales-csv/',
            '/canteen-admin/settings/',
            '/api/analytics/summary/',
        ]:
            self.assertEqual(ac.get(url).status_code, 200, f'Failed admin URL: {url}')

        # Admin creates a new category and food item
        cat_res = ac.post('/canteen-admin/categories/', {'action': 'create', 'name': 'Combos Test', 'description': 'Test'})
        self.assertEqual(cat_res.status_code, 302)
        new_cat = Category.objects.get(name='Combos Test')

        menu_res = ac.post(
            '/canteen-admin/menu/',
            {
                'action': 'create',
                'name': 'Special Chai Combo',
                'category': new_cat.id,
                'price': '45.00',
                'description': 'Chai + Samosa',
                'initial_stock': 15,
                'prep_time_minutes': 5,
                'is_veg': True,
                'available': True,
            },
        )
        self.assertEqual(menu_res.status_code, 302)
        self.assertTrue(MenuItem.objects.filter(name='Special Chai Combo').exists())

    def test_9_smart_queue_prediction(self):
        self.slot.capacity = 5
        self.slot.save()

        c1 = Client()
        c1.force_login(self.student)
        o1_res = c1.post(
            '/api/orders/',
            {
                'pickup_slot_id': self.slot.id,
                'items': [{'menu_item_id': self.samosa.id, 'quantity': 2}],
            },
            content_type='application/json',
        )
        self.assertEqual(o1_res.status_code, 201)
        o1_id = o1_res.json()['id']

        c2 = Client()
        c2.force_login(self.other_student)
        o2_res = c2.post(
            '/api/orders/',
            {
                'pickup_slot_id': self.slot.id,
                'items': [{'menu_item_id': self.samosa.id, 'quantity': 1}],
            },
            content_type='application/json',
        )
        self.assertEqual(o2_res.status_code, 201)
        o2_data = o2_res.json()
        self.assertIn('queue_prediction', o2_data)
        self.assertEqual(o2_data['queue_prediction']['pending_orders_count'], 1)
        self.assertEqual(o2_data['queue_prediction']['queue_position'], 2)
        self.assertGreater(o2_data['queue_prediction']['estimated_wait_minutes'], 0)

        # Student tracking page renders Smart Queue Estimate
        track_res = c2.get(reverse('orders:student_order_track', args=[o2_data['id']]))
        self.assertEqual(track_res.status_code, 200)
        self.assertContains(track_res, 'Estimated Wait')

        # Advancing order 1 to Ready reduces order 2's queue wait
        o2 = Order.objects.get(pk=o2_data['id'])
        before_wait = get_queue_prediction(order=o2)['estimated_wait_minutes']
        for st in ['Accepted', 'Preparing', 'Ready']:
            transition_order_status(order_id=o1_id, new_status=st, actor=self.staff)
        after_pred = get_queue_prediction(order=o2)
        self.assertEqual(after_pred['pending_orders_count'], 0)
        self.assertLessEqual(after_pred['estimated_wait_minutes'], before_wait)

    def test_10_food_waste_intelligence(self):
        # Create an overstocked low-demand item with zero sales
        overstocked = MenuItem.objects.create(
            name='Cold Pasta Salad',
            description='Slow moving salad',
            price=Decimal('80.00'),
            category=self.cat,
            available=True,
        )
        inv = overstocked.inventory
        inv.quantity = 30
        inv.availability_status = True
        inv.save()

        intel = get_food_waste_intelligence(days=14, limit=10)
        self.assertGreaterEqual(intel['high_risk_count'], 1)
        self.assertGreater(intel['total_surplus_units'], 0)
        names = [row['name'] for row in intel['low_demand_items']]
        self.assertIn('Cold Pasta Salad', names)

        ac = Client()
        ac.force_login(self.admin)
        dash_res = ac.get('/canteen-admin/dashboard/')
        self.assertContains(dash_res, 'Food Waste Intelligence')
        self.assertContains(dash_res, 'Cold Pasta Salad')

        ana_res = ac.get('/canteen-admin/analytics/')
        self.assertContains(ana_res, 'Next-Day Prep Planner')
        self.assertContains(ana_res, 'Cold Pasta Salad')

        api_res = ac.get('/api/analytics/summary/')
        self.assertEqual(api_res.status_code, 200)
        self.assertIn('waste_intelligence', api_res.json())

    def test_11_student_spending_insights_and_budget_update(self):
        c = Client()
        c.force_login(self.student)

        # Place an order worth ₹50 (2 x ₹25)
        order_res = c.post(
            '/api/orders/',
            {
                'pickup_slot_id': self.slot.id,
                'items': [{'menu_item_id': self.samosa.id, 'quantity': 2}],
            },
            content_type='application/json',
        )
        self.assertEqual(order_res.status_code, 201)

        insights = get_student_spending_insights(self.student, weekly_budget=Decimal('300.00'))
        self.assertEqual(insights['weekly_spent'], Decimal('50.00'))
        self.assertEqual(insights['remaining_budget'], Decimal('250.00'))
        self.assertEqual(insights['weekly_orders'], 1)
        self.assertEqual(insights['top_category'], 'Snacks')
        self.assertEqual(len(insights['daily_chart']['amounts']), 7)

        # Update weekly budget on student dashboard
        post_res = c.post(
            reverse('dashboard:student_dashboard'),
            {'action': 'update_budget', 'weekly_budget': '400'},
        )
        self.assertRedirects(post_res, '/student/dashboard/')

        dash_res = c.get('/student/dashboard/')
        self.assertEqual(dash_res.status_code, 200)
        self.assertContains(dash_res, 'Weekly Spending Insights')
        self.assertContains(dash_res, '₹350')


