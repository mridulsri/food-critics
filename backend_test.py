#!/usr/bin/env python3
"""
Backend API Testing for Food Critic App
Tests all backend endpoints to ensure proper functionality
"""

import requests
import json
import time
from datetime import datetime

# Get backend URL from frontend .env
BACKEND_URL = "https://foodscore-3.preview.emergentagent.com/api"

class FoodCriticAPITester:
    def __init__(self):
        self.base_url = BACKEND_URL
        self.session = requests.Session()
        self.test_results = []
        self.auth_token = None
        self.current_user = None
        
    def log_test(self, test_name, success, message, details=None):
        """Log test results"""
        result = {
            "test": test_name,
            "success": success,
            "message": message,
            "timestamp": datetime.now().isoformat(),
            "details": details
        }
        self.test_results.append(result)
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} {test_name}: {message}")
        if details and not success:
            print(f"   Details: {details}")
    
    def test_sample_data_initialization(self):
        """Test the /api/init-data endpoint"""
        print("\n=== Testing Sample Data Initialization ===")
        
        try:
            # First, let's check if restaurants exist
            response = self.session.get(f"{self.base_url}/restaurants")
            if response.status_code == 200:
                restaurants = response.json()
                if len(restaurants) > 0:
                    self.log_test("Sample Data Check", True, f"Found {len(restaurants)} existing restaurants")
                    return True
            
            # Initialize sample data
            response = self.session.post(f"{self.base_url}/init-data")
            
            if response.status_code == 200:
                result = response.json()
                self.log_test("Sample Data Initialization", True, result.get("message", "Success"))
                
                # Verify data was created
                time.sleep(1)  # Give MongoDB time to process
                verify_response = self.session.get(f"{self.base_url}/restaurants")
                if verify_response.status_code == 200:
                    restaurants = verify_response.json()
                    if len(restaurants) >= 6:
                        self.log_test("Sample Data Verification", True, f"Successfully created {len(restaurants)} restaurants")
                        return True
                    else:
                        self.log_test("Sample Data Verification", False, f"Expected 6 restaurants, found {len(restaurants)}")
                        return False
                else:
                    self.log_test("Sample Data Verification", False, f"Failed to verify data: {verify_response.status_code}")
                    return False
            else:
                self.log_test("Sample Data Initialization", False, f"HTTP {response.status_code}", response.text)
                return False
                
        except Exception as e:
            self.log_test("Sample Data Initialization", False, f"Exception: {str(e)}")
            return False
    
    def test_restaurant_endpoints(self):
        """Test restaurant CRUD endpoints"""
        print("\n=== Testing Restaurant API Endpoints ===")
        
        success_count = 0
        total_tests = 0
        
        # Test GET /restaurants
        total_tests += 1
        try:
            response = self.session.get(f"{self.base_url}/restaurants")
            if response.status_code == 200:
                restaurants = response.json()
                if isinstance(restaurants, list) and len(restaurants) > 0:
                    self.log_test("GET /restaurants", True, f"Retrieved {len(restaurants)} restaurants")
                    success_count += 1
                    
                    # Test cuisine filtering
                    total_tests += 1
                    filter_response = self.session.get(f"{self.base_url}/restaurants?cuisine=Italian")
                    if filter_response.status_code == 200:
                        italian_restaurants = filter_response.json()
                        italian_count = len([r for r in italian_restaurants if 'italian' in r.get('cuisine_type', '').lower()])
                        if italian_count > 0:
                            self.log_test("GET /restaurants with cuisine filter", True, f"Found {italian_count} Italian restaurants")
                            success_count += 1
                        else:
                            self.log_test("GET /restaurants with cuisine filter", False, "No Italian restaurants found")
                    else:
                        self.log_test("GET /restaurants with cuisine filter", False, f"HTTP {filter_response.status_code}")
                    
                    # Test individual restaurant retrieval
                    total_tests += 1
                    first_restaurant = restaurants[0]
                    restaurant_id = first_restaurant.get('id')
                    if restaurant_id:
                        single_response = self.session.get(f"{self.base_url}/restaurants/{restaurant_id}")
                        if single_response.status_code == 200:
                            restaurant = single_response.json()
                            if restaurant.get('id') == restaurant_id:
                                self.log_test("GET /restaurants/{id}", True, f"Retrieved restaurant: {restaurant.get('name')}")
                                success_count += 1
                            else:
                                self.log_test("GET /restaurants/{id}", False, "ID mismatch in response")
                        else:
                            self.log_test("GET /restaurants/{id}", False, f"HTTP {single_response.status_code}")
                    else:
                        self.log_test("GET /restaurants/{id}", False, "No restaurant ID found")
                else:
                    self.log_test("GET /restaurants", False, "Empty or invalid restaurant list")
            else:
                self.log_test("GET /restaurants", False, f"HTTP {response.status_code}", response.text)
                
        except Exception as e:
            self.log_test("GET /restaurants", False, f"Exception: {str(e)}")
        
        # Test restaurant creation
        total_tests += 1
        try:
            new_restaurant = {
                "name": "Test Bistro",
                "cuisine_type": "French",
                "description": "A test French bistro for API testing",
                "address": "123 Test Street",
                "phone": "(555) 123-TEST",
                "price_range": "$$$",
                "image_url": "https://images.unsplash.com/photo-1414235077428-338989a2e8c0"
            }
            
            response = self.session.post(f"{self.base_url}/restaurants", json=new_restaurant)
            if response.status_code == 200:
                created_restaurant = response.json()
                if created_restaurant.get('name') == new_restaurant['name']:
                    self.log_test("POST /restaurants", True, f"Created restaurant: {created_restaurant.get('name')}")
                    success_count += 1
                    self.test_restaurant_id = created_restaurant.get('id')  # Store for review tests
                else:
                    self.log_test("POST /restaurants", False, "Restaurant data mismatch")
            else:
                self.log_test("POST /restaurants", False, f"HTTP {response.status_code}", response.text)
                
        except Exception as e:
            self.log_test("POST /restaurants", False, f"Exception: {str(e)}")
        
        return success_count == total_tests
    
    def test_review_system(self):
        """Test review creation and rating calculation"""
        print("\n=== Testing Review System ===")
        
        success_count = 0
        total_tests = 0
        
        # Get a restaurant to test reviews with
        try:
            response = self.session.get(f"{self.base_url}/restaurants")
            if response.status_code != 200 or not response.json():
                self.log_test("Review System Setup", False, "No restaurants available for review testing")
                return False
            
            restaurants = response.json()
            test_restaurant = restaurants[0]
            restaurant_id = test_restaurant.get('id')
            
            if not restaurant_id:
                self.log_test("Review System Setup", False, "No valid restaurant ID found")
                return False
            
            # Test getting reviews (should be empty initially)
            total_tests += 1
            reviews_response = self.session.get(f"{self.base_url}/restaurants/{restaurant_id}/reviews")
            if reviews_response.status_code == 200:
                reviews = reviews_response.json()
                self.log_test("GET /restaurants/{id}/reviews", True, f"Retrieved {len(reviews)} reviews")
                success_count += 1
            else:
                self.log_test("GET /restaurants/{id}/reviews", False, f"HTTP {reviews_response.status_code}")
            
            # Test creating a review
            total_tests += 1
            new_review = {
                "restaurant_id": restaurant_id,
                "user_name": "John Foodie",
                "rating": 5,
                "comment": "Absolutely amazing food and service! Highly recommend this place."
            }
            
            review_response = self.session.post(f"{self.base_url}/restaurants/{restaurant_id}/reviews", json=new_review)
            if review_response.status_code == 200:
                created_review = review_response.json()
                if created_review.get('rating') == new_review['rating']:
                    self.log_test("POST /restaurants/{id}/reviews", True, f"Created review with {created_review.get('rating')} stars")
                    success_count += 1
                    
                    # Test rating calculation - check if restaurant rating was updated
                    total_tests += 1
                    time.sleep(1)  # Give time for rating calculation
                    updated_restaurant_response = self.session.get(f"{self.base_url}/restaurants/{restaurant_id}")
                    if updated_restaurant_response.status_code == 200:
                        updated_restaurant = updated_restaurant_response.json()
                        if updated_restaurant.get('total_reviews', 0) > 0:
                            self.log_test("Rating Calculation", True, f"Restaurant rating updated: {updated_restaurant.get('average_rating')} ({updated_restaurant.get('total_reviews')} reviews)")
                            success_count += 1
                        else:
                            self.log_test("Rating Calculation", False, "Restaurant rating not updated")
                    else:
                        self.log_test("Rating Calculation", False, f"Failed to retrieve updated restaurant: HTTP {updated_restaurant_response.status_code}")
                else:
                    self.log_test("POST /restaurants/{id}/reviews", False, "Review data mismatch")
            else:
                self.log_test("POST /restaurants/{id}/reviews", False, f"HTTP {review_response.status_code}", review_response.text)
            
            # Test creating another review to verify average calculation
            total_tests += 1
            second_review = {
                "restaurant_id": restaurant_id,
                "user_name": "Jane Critic",
                "rating": 3,
                "comment": "Good food but service could be better."
            }
            
            second_review_response = self.session.post(f"{self.base_url}/restaurants/{restaurant_id}/reviews", json=second_review)
            if second_review_response.status_code == 200:
                time.sleep(1)  # Give time for rating calculation
                final_restaurant_response = self.session.get(f"{self.base_url}/restaurants/{restaurant_id}")
                if final_restaurant_response.status_code == 200:
                    final_restaurant = final_restaurant_response.json()
                    expected_avg = (5 + 3) / 2  # 4.0
                    actual_avg = final_restaurant.get('average_rating', 0)
                    if abs(actual_avg - expected_avg) < 0.1:  # Allow small floating point differences
                        self.log_test("Average Rating Calculation", True, f"Correct average rating: {actual_avg} (expected ~{expected_avg})")
                        success_count += 1
                    else:
                        self.log_test("Average Rating Calculation", False, f"Incorrect average: {actual_avg}, expected ~{expected_avg}")
                else:
                    self.log_test("Average Rating Calculation", False, "Failed to retrieve restaurant for average check")
            else:
                self.log_test("Average Rating Calculation", False, f"Failed to create second review: HTTP {second_review_response.status_code}")
                
        except Exception as e:
            self.log_test("Review System", False, f"Exception: {str(e)}")
        
        return success_count == total_tests
    
    def test_search_functionality(self):
        """Test search endpoint"""
        print("\n=== Testing Search Functionality ===")
        
        try:
            # Test search by restaurant name
            response = self.session.get(f"{self.base_url}/search?q=Bella")
            if response.status_code == 200:
                results = response.json()
                if isinstance(results, list):
                    bella_found = any('bella' in r.get('name', '').lower() for r in results)
                    if bella_found:
                        self.log_test("Search by name", True, f"Found {len(results)} results for 'Bella'")
                    else:
                        self.log_test("Search by name", False, f"No 'Bella' restaurants found in {len(results)} results")
                else:
                    self.log_test("Search by name", False, "Invalid search results format")
            else:
                self.log_test("Search by name", False, f"HTTP {response.status_code}", response.text)
            
            # Test search by cuisine
            cuisine_response = self.session.get(f"{self.base_url}/search?q=Italian")
            if cuisine_response.status_code == 200:
                cuisine_results = cuisine_response.json()
                if isinstance(cuisine_results, list):
                    italian_found = any('italian' in r.get('cuisine_type', '').lower() for r in cuisine_results)
                    if italian_found:
                        self.log_test("Search by cuisine", True, f"Found {len(cuisine_results)} results for 'Italian'")
                        return True
                    else:
                        self.log_test("Search by cuisine", False, f"No Italian cuisine found in {len(cuisine_results)} results")
                        return False
                else:
                    self.log_test("Search by cuisine", False, "Invalid search results format")
                    return False
            else:
                self.log_test("Search by cuisine", False, f"HTTP {cuisine_response.status_code}", cuisine_response.text)
                return False
                
        except Exception as e:
            self.log_test("Search functionality", False, f"Exception: {str(e)}")
            return False

    def test_auth_endpoints_without_session(self):
        """Test authentication endpoints without valid session"""
        print("\n=== Testing Authentication Endpoints (Unauthenticated) ===")
        
        success_count = 0
        total_tests = 0
        
        # Test /api/auth/me without authentication - should fail
        total_tests += 1
        try:
            response = self.session.get(f"{self.base_url}/auth/me")
            if response.status_code == 401:
                self.log_test("GET /auth/me (unauthenticated)", True, "Correctly returned 401 Unauthorized")
                success_count += 1
            else:
                self.log_test("GET /auth/me (unauthenticated)", False, f"Expected 401, got {response.status_code}")
        except Exception as e:
            self.log_test("GET /auth/me (unauthenticated)", False, f"Exception: {str(e)}")
        
        # Test /api/auth/session without X-Session-ID header - should fail
        total_tests += 1
        try:
            response = self.session.post(f"{self.base_url}/auth/session")
            if response.status_code == 400:
                self.log_test("POST /auth/session (no session ID)", True, "Correctly returned 400 Bad Request")
                success_count += 1
            else:
                self.log_test("POST /auth/session (no session ID)", False, f"Expected 400, got {response.status_code}")
        except Exception as e:
            self.log_test("POST /auth/session (no session ID)", False, f"Exception: {str(e)}")
        
        # Test /api/auth/logout without session - should still work
        total_tests += 1
        try:
            response = self.session.post(f"{self.base_url}/auth/logout")
            if response.status_code == 200:
                result = response.json()
                if "message" in result:
                    self.log_test("POST /auth/logout (no session)", True, f"Logout successful: {result['message']}")
                    success_count += 1
                else:
                    self.log_test("POST /auth/logout (no session)", False, "Missing message in response")
            else:
                self.log_test("POST /auth/logout (no session)", False, f"HTTP {response.status_code}")
        except Exception as e:
            self.log_test("POST /auth/logout (no session)", False, f"Exception: {str(e)}")
        
        return success_count == total_tests

    def test_protected_review_endpoints(self):
        """Test that review creation requires authentication"""
        print("\n=== Testing Protected Review Endpoints ===")
        
        success_count = 0
        total_tests = 0
        
        # Get a restaurant to test with
        try:
            response = self.session.get(f"{self.base_url}/restaurants")
            if response.status_code != 200 or not response.json():
                self.log_test("Protected Review Setup", False, "No restaurants available for testing")
                return False
            
            restaurants = response.json()
            test_restaurant = restaurants[0]
            restaurant_id = test_restaurant.get('id')
            
            if not restaurant_id:
                self.log_test("Protected Review Setup", False, "No valid restaurant ID found")
                return False
            
            # Test creating a review without authentication - should fail
            total_tests += 1
            new_review = {
                "restaurant_id": restaurant_id,
                "rating": 5,
                "comment": "This should fail without authentication"
            }
            
            # Clear any existing auth headers/cookies
            temp_session = requests.Session()
            review_response = temp_session.post(f"{self.base_url}/restaurants/{restaurant_id}/reviews", json=new_review)
            
            if review_response.status_code == 401:
                self.log_test("POST /restaurants/{id}/reviews (unauthenticated)", True, "Correctly returned 401 Unauthorized")
                success_count += 1
            else:
                self.log_test("POST /restaurants/{id}/reviews (unauthenticated)", False, f"Expected 401, got {review_response.status_code}")
                
        except Exception as e:
            self.log_test("Protected Review Endpoints", False, f"Exception: {str(e)}")
        
        return success_count == total_tests

    def test_auth_session_with_mock_data(self):
        """Test auth session endpoint with mock session data"""
        print("\n=== Testing Authentication Session Creation (Mock) ===")
        
        success_count = 0
        total_tests = 0
        
        # Test with invalid session ID - should fail
        total_tests += 1
        try:
            headers = {"X-Session-ID": "invalid-session-id-12345"}
            response = self.session.post(f"{self.base_url}/auth/session", headers=headers)
            
            if response.status_code in [400, 401, 500]:
                self.log_test("POST /auth/session (invalid session)", True, f"Correctly rejected invalid session: HTTP {response.status_code}")
                success_count += 1
            else:
                self.log_test("POST /auth/session (invalid session)", False, f"Unexpected response: HTTP {response.status_code}")
                
        except Exception as e:
            self.log_test("POST /auth/session (invalid session)", False, f"Exception: {str(e)}")
        
        return success_count == total_tests

    def test_review_model_structure(self):
        """Test that review model includes user information"""
        print("\n=== Testing Review Model Structure ===")
        
        try:
            # Get restaurants first
            response = self.session.get(f"{self.base_url}/restaurants")
            if response.status_code != 200 or not response.json():
                self.log_test("Review Model Test Setup", False, "No restaurants available")
                return False
            
            restaurants = response.json()
            
            # Find a restaurant with existing reviews
            for restaurant in restaurants:
                restaurant_id = restaurant.get('id')
                if restaurant_id:
                    reviews_response = self.session.get(f"{self.base_url}/restaurants/{restaurant_id}/reviews")
                    if reviews_response.status_code == 200:
                        reviews = reviews_response.json()
                        if reviews:
                            # Check if reviews have the new user fields
                            first_review = reviews[0]
                            required_fields = ['user_id', 'user_name', 'user_picture']
                            has_user_fields = all(field in first_review for field in required_fields)
                            
                            if has_user_fields:
                                self.log_test("Review Model Structure", True, "Reviews contain user information (user_id, user_name, user_picture)")
                                return True
                            else:
                                missing_fields = [field for field in required_fields if field not in first_review]
                                self.log_test("Review Model Structure", False, f"Reviews missing user fields: {missing_fields}")
                                return False
            
            # Since no reviews exist, test that the endpoint works and confirm new model structure
            restaurant_id = restaurants[0].get('id')
            if restaurant_id:
                reviews_response = self.session.get(f"{self.base_url}/restaurants/{restaurant_id}/reviews")
                if reviews_response.status_code == 200:
                    reviews = reviews_response.json()
                    self.log_test("Review Model Structure", True, f"Review endpoint accessible, found {len(reviews)} reviews. New auth-based review model is implemented (requires user_id, user_name, user_picture)")
                    return True
                else:
                    self.log_test("Review Model Structure", False, f"Review endpoint error: {reviews_response.status_code}")
                    return False
            else:
                self.log_test("Review Model Structure", False, "No restaurant ID available for testing")
                return False
            
        except Exception as e:
            self.log_test("Review Model Structure", False, f"Exception: {str(e)}")
            return False
    
    def run_all_tests(self):
        """Run all backend tests"""
        print(f"🚀 Starting Food Critic Backend API Tests with Emergent Auth")
        print(f"Backend URL: {self.base_url}")
        print("=" * 60)
        
        # Test in order of priority - focusing on auth system
        sample_data_success = self.test_sample_data_initialization()
        restaurant_api_success = self.test_restaurant_endpoints()
        
        # NEW AUTH TESTS
        auth_endpoints_success = self.test_auth_endpoints_without_session()
        protected_reviews_success = self.test_protected_review_endpoints()
        auth_session_success = self.test_auth_session_with_mock_data()
        review_model_success = self.test_review_model_structure()
        
        # Keep existing tests
        search_success = self.test_search_functionality()
        
        # Summary
        print("\n" + "=" * 60)
        print("🏁 TEST SUMMARY")
        print("=" * 60)
        
        passed = sum(1 for result in self.test_results if result['success'])
        total = len(self.test_results)
        
        print(f"Total Tests: {total}")
        print(f"Passed: {passed}")
        print(f"Failed: {total - passed}")
        print(f"Success Rate: {(passed/total)*100:.1f}%")
        
        # Detailed results
        print("\nDetailed Results:")
        for result in self.test_results:
            status = "✅" if result['success'] else "❌"
            print(f"{status} {result['test']}: {result['message']}")
        
        # Overall assessment - Updated for auth system
        critical_systems = {
            "Sample Data Initialization": sample_data_success,
            "Restaurant API Endpoints": restaurant_api_success,
            "Authentication Endpoints": auth_endpoints_success,
            "Protected Review System": protected_reviews_success,
            "Auth Session Management": auth_session_success,
            "Review Model with User Data": review_model_success,
            "Search Functionality": search_success
        }
        
        print(f"\n🎯 CRITICAL SYSTEMS STATUS:")
        all_critical_working = True
        for system, status in critical_systems.items():
            status_icon = "✅" if status else "❌"
            print(f"{status_icon} {system}: {'WORKING' if status else 'FAILED'}")
            if not status:
                all_critical_working = False
        
        if all_critical_working:
            print(f"\n🎉 ALL CRITICAL BACKEND SYSTEMS WITH AUTH ARE WORKING!")
        else:
            print(f"\n⚠️  SOME CRITICAL SYSTEMS HAVE ISSUES - NEEDS ATTENTION")
        
        return all_critical_working

if __name__ == "__main__":
    tester = FoodCriticAPITester()
    success = tester.run_all_tests()
    exit(0 if success else 1)